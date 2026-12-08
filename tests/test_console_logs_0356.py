from app import config, console_logs, executor


def test_large_console_capture_preserves_complete_megabyte():
    log=b'TASK example\n'*100000+b'PLAY RECAP\nfailed=1\n'
    capture=console_logs.ConsoleCapture(config.MAX_ANSIBLE_LOG_BYTES)
    for i in range(0,len(log),65536):
        capture.append(log[i:i+65536])
    assert capture.text()==log.decode()
    assert executor.scrub(capture.text(),{},config.MAX_ANSIBLE_LOG_BYTES)==log.decode()


def test_bounded_capture_preserves_tail_and_redacts():
    c=console_logs.ConsoleCapture(1024)
    c.append(b'BEGIN\n'+b'x'*3000)
    c.append(b'\nPLAY RECAP failed=1 secret-value')
    text=executor.scrub(c.text(),{'password':'secret-value'},1024)
    assert text.startswith('BEGIN')
    assert 'PLAY RECAP failed=1 [SECRET]' in text
    assert console_logs.MARKER in text
    assert len(text.encode())<=1024
