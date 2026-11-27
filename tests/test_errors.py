from texter.engine import ModelDownloadError, human_error


def test_download_error_is_shown_as_written():
    message = "Связь с Hugging Face оборвалась"
    assert human_error(ModelDownloadError(message)) == message


def test_dns_failure_asks_to_retry_the_same_download():
    text = human_error(OSError("[Errno 11001] getaddrinfo failed"))
    assert "Hugging Face" in text
    assert "Распознать" in text
