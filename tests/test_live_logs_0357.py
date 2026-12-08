from app import live_logs


def test_redaction_across_packets():
    r=live_logs.StreamRedactor({'token':'example-secret'})
    output=r.feed(b'hello example-')+r.feed(b'secret world')+r.feed(final=True)
    assert output==b'hello [SECRET] world'


def test_live_registry_bound_and_lifecycle():
    append,finish=live_logs.begin(42,{'id':'one','name':'Deploy'},1)
    try:
        append(b'x'*(live_logs.LIVE_BYTES+100))
        append(b'PLAY RECAP')
        data=live_logs.snapshot(42)
        assert data['attempt']==1
        assert data['output'].endswith('PLAY RECAP')
        assert len(data['output'])==live_logs.LIVE_BYTES
        assert live_logs.snapshot(43) is None
    finally:
        finish()
    assert live_logs.snapshot(42) is None


def test_old_attempt_cannot_modify_new_attempt():
    a,old=live_logs.begin(42,{'id':'one','name':'Deploy'},1)
    b,new=live_logs.begin(42,{'id':'one','name':'Deploy'},2)
    try:
        a(b'old')
        old()
        b(b'new')
        assert live_logs.snapshot(42)['output']=='new'
    finally:
        new()
