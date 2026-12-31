"""Instrument the exported internal replay only. Emit plain text integer counters to a side file."""
from pathlib import Path

EXTRA = """
sends batch_peak first_count first_span first_payload first_cap first_slots
pending_payload pending_payload_peak pending_peak gap_peak span_peak held_peak
next_start next_end total_payload emitted emitted_bytes
""".split()
ORIGINAL = "started joined active scheduled evaluated committed offset peak_slots peak_reply full late".split()
GAUGE = """
window_cap queue_cap copies inputs outputs replies copies_total replies_total
copies_peak inputs_peak outputs_peak replies_peak payload_peak retained_peak
at_peak_copies at_peak_inputs at_peak_outputs at_peak_replies at_peak_queue
""".split()


def instrument(files, replace):
    main = files['src/parallel.rt']
    worker = files['src/parallel/worker.rt']
    gauge = Path(__file__).with_name('gauge.rt').read_text() + '\n'
    declarations = '\n'.join('    '+k+': usize,' for k in EXTRA)
    lines = [(k, 'self.'+k) for k in ORIGINAL+EXTRA]+[(k,'g.'+k) for k in GAUGE]
    lines = [('cancelled_'+k if k in ('copies', 'inputs', 'outputs', 'replies') else k, v) for k,v in lines]
    lines += [('resume', 'reason(self.resume)'), ('later', 'reason(self.later_error)'),
              ('range_size','std::mem::size_of::<crate::json::ranges::JsonRange>()'),
              ('row_size', 'batch_table(1)'), ('record_size','reply_table(1)')]
    print_stats = '\n'.join('        writeln!(out, "'+k+' {}", '+value+').expect("write stats");'
                            for k, value in lines)
    gauge = replace(gauge, '        // OUTPUT', print_stats)
    main = replace(main, 'use std::fs::File;', 'use std::fs::File;\nuse std::sync::{Arc, Mutex};')
    main = replace(main, 'struct Stats {', 'struct Stats {\n    gauge: Gauge,\n'+declarations)
    main = replace(main, '        let mut pool = Vec::new();',
                   '''        let gauge = Arc::new(Mutex::new(Gauge::default()));
        self.stats.snapshot(ranges, &gauge);
        let mut pool = Vec::new();''')
    main = replace(main, 'worker::launch(plan.clone(), program.printer.clone(), compact, limit)',
                   'worker::launch(plan.clone(), program.printer.clone(), compact, limit, gauge.clone())')
    main = replace(main, 'self.coordinate(ranges, &pool, out)', 'self.coordinate(ranges, &pool, out, &gauge)')
    main = replace(main, '        result\n    }\n\n    #[unconfined]\n    fn coordinate',
                   '''        self.stats.snapshot(ranges, &gauge);
        self.stats.gauge = *gauge.lock();
        result
    }

    #[unconfined]
    fn coordinate''')
    main = replace(main, 'ranges: &mut JsonRanges<R>, pool: &[Worker], out: &mut dyn Write,',
                   'ranges: &mut JsonRanges<R>, pool: &[Worker], out: &mut dyn Write, gauge: &Mutex<Gauge>,')
    main = replace(main, '                for _ in 0..self.batch {',
                   '''                let mut batch_cap = 0usize;
                let mut payload = 0usize;
                for _ in 0..self.batch {''')
    main = replace(main, '                            batch.rows.push((bytes.to_vec(), r.end));',
                   '''                            self.stats.pending_payload = self.stats.pending_payload.saturating_add(bytes.len());
                            self.stats.snapshot(ranges, gauge);
                            let prior = batch.rows.capacity();
                            let row = bytes.to_vec();
                            let cap = row.capacity();
                            batch_cap = batch_cap.saturating_add(cap);
                            payload = payload.saturating_add(bytes.len());
                            self.stats.total_payload = self.stats.total_payload.saturating_add(bytes.len());
                            batch.rows.push((row, r.end));
                            gauge.lock().copy_in(cap, batch_table(batch.rows.capacity().saturating_sub(prior)));''')
    main = replace(main, '                if batch.rows.is_empty() { break; }',
                   '''                self.stats.snapshot(ranges, gauge);
                if batch.rows.is_empty() { break; }
                if self.stats.sends == 0 {
                    self.stats.first_count = batch.rows.len();
                    self.stats.first_span = self.stats.span_peak;
                    self.stats.first_payload = payload;
                    self.stats.first_cap = batch_cap;
                    self.stats.first_slots = batch_table(batch.rows.capacity());
                }
                self.stats.batch_peak = self.stats.batch_peak.max(batch.rows.len());''')
    main = replace(main, '                pending += 1;',
                   '''                self.stats.sends = self.stats.sends.saturating_add(1);
                pending += 1;''')
    main = replace(main, '            let mut number = reply.first;',
                   '''            let slots = reply_table(reply.records.capacity());
            let mut number = reply.first;''')
    main = replace(main, '                    last = status;',
                   '''                    self.stats.emitted = self.stats.emitted.saturating_add(1);
                    self.stats.emitted_bytes = self.stats.emitted_bytes.saturating_add(bytes.len());
                    last = status;''')
    main = replace(main, '                // The sole release point, after successful writes and flush.',
                   '''                let cap = bytes.capacity();
                drop(bytes);
                gauge.lock().release_out(cap, 0);
                let len = ranges.bytes(number).expect("ready row").len();
                self.stats.pending_payload = self.stats.pending_payload.checked_sub(len).expect("logical row");
                // The sole release point, after successful writes and flush.''')
    main = replace(main, '            if let Some(reason) = reply.resume {',
                   '''            gauge.lock().release_out(0, slots);
            if let Some(reason) = reply.resume {''')
    main = replace(main, '    let mut request = Request::new(count);',
                   '''    let mut request = Request::new(count);
    let mut report_path = None;
    if mode == "queue" {
        let window = number(args.next());
        let path = args.next().and_then(|s| s.into_string().ok()).expect("path");
        verify_queue(count, window, &path);
        return;
    }''')
    main = replace(main, '    if mode == "one" {',
                   '''    if mode == "measure" || mode == "hold" {
        request.delay_first = mode == "hold";
        request.batch = number(args.next());
        request.window = number(args.next());
        request.waiting = number(args.next());
        report_path = Some(args.next().and_then(|s| s.into_string().ok()).expect("side file"));
    } else if mode == "one" {''')
    main = replace(main, '    if mode == "probe" {',
                   '''    if let Some(path) = report_path { request.stats.store(&path); }
    if mode == "probe" {''')
    worker = replace(worker, 'use super::{query::Query, Resume};',
                     'use super::{batch_table, query::Query, reply_table, Gauge, Resume};')
    worker = replace(worker, '    mail: Mutex<Mail>,', '    gauge: Arc<Mutex<Gauge>>,\n    mail: Mutex<Mail>,')
    worker = replace(worker, 'pub(super) fn launch(plan: Query<String>, printer: Printer, compact: bool, limit: usize)',
                     'pub(super) fn launch(plan: Query<String>, printer: Printer, compact: bool, limit: usize, gauge: Arc<Mutex<Gauge>>)')
    worker = replace(worker, '        mail: Mutex::new(Mail::default()),',
                     '        gauge, mail: Mutex::new(Mail::default()),')
    worker = replace(worker, '            for (row, end) in job.rows {',
                     '''            let slots = batch_table(job.rows.capacity());
            let mut remaining = 0usize;
            for (row, _) in &job.rows { remaining = remaining.saturating_add(row.capacity()); }
            for (row, end) in job.rows {''')
    worker = replace(worker, '                        reply.records.push((bytes, last, end));',
                     '''                        let cap = bytes.capacity();
                        let prior = reply.records.capacity();
                        reply.records.push((bytes, last, end));
                        self.gauge.lock().copy_out(cap, reply_table(reply.records.capacity().saturating_sub(prior)));''')
    worker = replace(worker, '                }\n            }\n\n            let mut mail = self.mail.lock();',
                     '''                }
                let cap = row.capacity();
                drop(row);
                remaining = remaining.checked_sub(cap).expect("row capacity");
                self.gauge.lock().release_in(cap, 0);
            }
            self.gauge.lock().release_in(remaining, slots);

            let mut mail = self.mail.lock();''')
    files['src/parallel.rt'] = main + gauge
    files['src/parallel/worker.rt'] = worker
    files['src/json/ranges.rt'] += """
impl<R: Read + Drop> JsonRanges<R> {
    pub(crate) fn profile(&self) -> (usize, usize, usize, usize, usize, usize, usize) {
        let win = &self.reader.text;
        let count = self.pending.len();
        let table = self.pending.capacity().saturating_mul(std::mem::size_of::<JsonRange>());
        let end = self.pending.back().map_or(self.committed.end, |r| r.end);
        let first = self.pending.front();
        (win.bytes.capacity(), table, win.end.saturating_sub(win.head), count,
            end.saturating_sub(self.committed.end), first.map_or(0, |r| r.start), first.map_or(0, |r| r.end))
    }
}
"""
