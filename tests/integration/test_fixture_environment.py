"""Docker-free regressions for actual runner isolation/cleanup defects."""


def test_fixture_overrides_exported_mongo_names(monkeypatch,stack_factory):
    monkeypatch.setenv('MONGODB_DATABASE','foreign_database_canary')
    monkeypatch.setenv('MONGODB_LINKS_COLLECTION','foreign_collection_canary')
    value = stack_factory()
    try:
        inherited_database = 'MONGODB_DATABASE' in value.environment
        inherited_collection = 'MONGODB_LINKS_COLLECTION' in value.environment
        assert not inherited_database, 'Unexpected inherited MongoDB database override'
        assert not inherited_collection, 'Unexpected inherited MongoDB collection override'
        text = value.env_file.read_text()
        fixed_names = 'MONGODB_DATABASE=linqo\n' in text and 'MONGODB_LINKS_COLLECTION=links\n' in text
        assert fixed_names, 'Generated test env must pin the intended database/collection'
    finally:
        value.client.close()
        value.directory.cleanup()


def test_log_capture_error_does_not_skip_compose_cleanup(monkeypatch,tmp_path,stack_factory):
    value = stack_factory()
    monkeypatch.setitem(value.finish.__globals__,'ROOT',tmp_path)
    calls = []
    def dc(*arguments,**kwargs):
        calls.append(arguments)
        if arguments[0] == 'logs':
            raise RuntimeError('simulated log capture failure')
        return ''
    monkeypatch.setattr(value,'dc',dc)
    try:
        value.finish()
    except RuntimeError:
        pass
    assert any(parts[0] == 'down' for parts in calls), 'Evidence error skipped container/volume cleanup'
    assert value.evidence['cleanup'].startswith('PASS')
    assert value.evidence['log_capture_errors']
