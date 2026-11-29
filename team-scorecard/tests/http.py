def response_body(response):
    if not response.streaming:
        return response.content
    if not hasattr(response, "_assertion_body"):
        response._assertion_body = b"".join(response.streaming_content)
    return response._assertion_body
