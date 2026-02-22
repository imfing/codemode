from codemode import HostCallRequest, RunCompleted, RunFailed, RunEvent


def test_event_types_importable():
    assert HostCallRequest.__name__ == "HostCallRequest"
    assert RunCompleted.__name__ == "RunCompleted"
    assert RunFailed.__name__ == "RunFailed"
