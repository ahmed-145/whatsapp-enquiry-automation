PY ?= python3
RUN ?= runs/2026-12-11-run-1

.PHONY: help test serve demo report reminders clean

help:
	@echo "make test     run the test suite (stdlib unittest, no install)"
	@echo "make serve    open the local enquiry console on port 8000"
	@echo "make demo     replay the synthetic conversations and write $(RUN)"
	@echo "make report   print the weekly report from the last demo run"
	@echo "make reminders  run the reminder job for one moment in time (AT=...)"
	@echo "make clean    remove generated databases and transcripts"

test:
	$(PY) -m unittest discover -s tests -t .

serve:
	$(PY) -m enquiry.cli serve --port 8000 --db console.db

demo:
	$(PY) -m enquiry.cli demo --out $(RUN)

report:
	$(PY) -m enquiry.cli report --db $(RUN)/enquiry.db \
		--since 2026-12-05 --until 2026-12-11T23:59:59

AT ?= 2026-12-06T08:00:00
reminders:
	$(PY) -m enquiry.cli reminders --db $(RUN)/enquiry.db --at $(AT)

clean:
	rm -f $(RUN)/enquiry.db $(RUN)/outbound.jsonl $(RUN)/fixtures.json
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
