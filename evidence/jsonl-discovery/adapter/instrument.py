"""Inject source-level observations only into the count build of the offline probe."""

fields = """
value_returns skip_returns null_returns literal_nulls ints fast_ints bools floats
skip_ints skip_bools skip_floats skip_literal_nulls skip_numbers
text_values byte_values skip_byte_wrappers number_strings objects arrays maps value_bytes
quoted_keys key_strings key_bytes
skip_strings skip_string_bytes skip_objects skip_arrays
array_pushes field_inserts number_prefix_bytes
""".split()
derived = {
    'inline_scalars': 'ints bools floats literal_nulls',
    'skip_inline_scalars': 'skip_ints skip_bools skip_floats skip_literal_nulls',
    'materialized_values': 'text_values byte_values number_strings objects arrays maps key_strings',
    'materialized_bytes': 'value_bytes key_bytes',
    'containers': 'objects arrays maps',
}
def record():
    body='\n#[derive(Default, Drop)]\npub(crate) struct Counts {\n'
    body+=''.join(f'    pub(crate) {f}: usize,\n' for f in fields)
    body+='}\n'
    body+='''
impl Counts {
    pub(crate) fn observe_key(&mut self, key: &Value) {
        self.quoted_keys = self.quoted_keys.saturating_add(1);
        let len = match key {
            Value::Str(s) => s.len(),
            Value::Raw(bytes) => bytes.len(),
            _ => return,
        };
        self.key_strings = self.key_strings.saturating_add(1);
        self.key_bytes = self.key_bytes.saturating_add(len);
    }

    pub(crate) fn observe(&mut self, value: &Value, skip: bool, token: Option<u8>) {
        self.value_returns = self.value_returns.saturating_add(1);
        if skip {
            self.skip_returns = self.skip_returns.saturating_add(1);
            match token {
                Some(b'{') => self.skip_objects = self.skip_objects.saturating_add(1),
                Some(b'[') => self.skip_arrays = self.skip_arrays.saturating_add(1),
                _ => {}
            }
        }
        match value {
            Value::Null => {
                self.null_returns = self.null_returns.saturating_add(1);
                if token == Some(b'n') {
                    self.literal_nulls = self.literal_nulls.saturating_add(1);
                    if skip { self.skip_literal_nulls = self.skip_literal_nulls.saturating_add(1); }
                }
            }
            Value::Bool(_) => {
                self.bools = self.bools.saturating_add(1);
                if skip { self.skip_bools = self.skip_bools.saturating_add(1); }
            }
            Value::Int(_) => {
                self.ints = self.ints.saturating_add(1);
                if skip { self.skip_ints = self.skip_ints.saturating_add(1); }
            }
            Value::Float(_) => {
                self.floats = self.floats.saturating_add(1);
                if skip { self.skip_floats = self.skip_floats.saturating_add(1); }
            }
            Value::Str(s) => {
                self.text_values = self.text_values.saturating_add(1);
                self.value_bytes = self.value_bytes.saturating_add(s.len());
            }
            Value::Raw(s) => {
                self.text_values = self.text_values.saturating_add(1);
                self.value_bytes = self.value_bytes.saturating_add(s.len());
            }
            Value::Bytes(s) => {
                if skip && s.is_empty() {
                    self.skip_byte_wrappers = self.skip_byte_wrappers.saturating_add(1);
                } else {
                    self.byte_values = self.byte_values.saturating_add(1);
                    self.value_bytes = self.value_bytes.saturating_add(s.len());
                }
            }
            Value::Big(s) | Value::Decimal(s) => {
                self.number_strings = self.number_strings.saturating_add(1);
                self.value_bytes = self.value_bytes.saturating_add(s.len());
            }
            Value::Object(_) => self.objects = self.objects.saturating_add(1),
            Value::Array(_) => self.arrays = self.arrays.saturating_add(1),
            Value::Map(_) => self.maps = self.maps.saturating_add(1),
        }
    }

    fn json(&self) -> String {
        let mut s = "{".to_string();
'''
    expr={k:'self.'+k for k in fields}
    for key,parts in derived.items():
        first,*rest=parts.split()
        expr[key]='self.'+first+''.join(f'.saturating_add(self.{other})' for other in rest)
    for idx, (k,v) in enumerate(expr.items()):
        prefix=',' if idx else ''
        body+=f'        s.push_str(&format!("{prefix}\\"{k}\\":{{}}", {v}));\n'
    return body+'''        s.push('}');
        s
    }
}
'''

def instrument(reader,ranges,replace):
    reader=replace(reader,'struct Reader<S: Source> {','struct Reader<S: Source> {\n    probe: crate::probe::Counts,')
    reader=replace(reader,'            eof: S::FIXED,','            eof: S::FIXED,\n            probe: crate::probe::Counts::default(),')
    reader=replace(reader,'// LOAD_COUNTS','reader.probe = std::mem::take(counts);')
    reader=replace(reader,'// SAVE_COUNTS','*counts = reader.probe;')
    get='*counts = std::mem::take(&mut self.reader.probe);'
    reader=replace(reader,'// GET_COUNTS',get)
    ranges=replace(ranges,'// GET_COUNTS',get)

    # Keep the original peek, recursion, and match arms. Count only successfully returned values.
    first=reader.index('    fn value(&mut self, depth:')
    last=reader.index('    fn array(&mut self',first)
    old=reader[first:last]
    new=replace(old,'        match self.peek() {','''        let skip = matches!(keep, Keep::Skip);
        let token = self.peek();
        let parsed = match token {''')
    new=replace(new,'        }\n    }\n\n','''        };
        if let Ok(value) = &parsed {
            self.probe.observe(value, skip, token);
        }
        parsed
    }

''')
    reader=replace(reader,old,new)

    # Keys can be parsed as JSON values in XJON. The observation here is only for quoted keys.
    first=reader.index('    fn object(&mut self, depth:')
    last=reader.index('    fn scalar(&mut self',first)
    old=reader[first:last]
    new=replace(old,'''            let key = if self.peek() == Some(b'"') {''','''            let quoted = self.peek() == Some(b'"');
            let key = if quoted {''')
    new=replace(new,"            if !self.take(b':') {","            if quoted { self.probe.observe_key(&key); }\n            if !self.take(b':') {")
    new=replace(new,'            if retain || keys_only {','''            if retain || keys_only {
                self.probe.field_inserts = self.probe.field_inserts.saturating_add(1);''')
    reader=replace(reader,old,new)
    reader=replace(reader,'                items.push(item);','''                self.probe.array_pushes = self.probe.array_pushes.saturating_add(1);
                items.push(item);''')
    reader=replace(reader,'                return Ok(Value::Int(n));','''                self.probe.fast_ints = self.probe.fast_ints.saturating_add(1);
                return Ok(Value::Int(n));''')
    reader=replace(reader,'''        if !keep {
            return Ok(Value::Null);
        }
        let start = self.number_start''','''        if !keep {
            self.probe.skip_numbers = self.probe.skip_numbers.saturating_add(1);
            return Ok(Value::Null);
        }
        let start = self.number_start''')
    reader=replace(reader,'            self.prefix.extend_from_bytes(bytes);','''            self.probe.number_prefix_bytes = self.probe.number_prefix_bytes.saturating_add(bytes.len());
            self.prefix.extend_from_bytes(bytes);''')
    reader=replace(reader,'                    return Ok(if keep { raw(result) } else { Value::Null });','''                    if !keep {
                        self.probe.skip_strings = self.probe.skip_strings.saturating_add(1);
                        self.probe.skip_string_bytes = self.probe.skip_string_bytes.saturating_add(result.len());
                    }
                    return Ok(if keep { raw(result) } else { Value::Null });''')
    return reader,ranges,record()
