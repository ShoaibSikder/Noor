from rest_framework.renderers import JSONRenderer


class Envelope(JSONRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = renderer_context["response"]
        if response.status_code == 204:
            return b""
        if response.status_code >= 400:
            body = {
                "success": False,
                "error": {
                    "code": "HTTP_" + str(response.status_code),
                    "message": (
                        str(data.get("detail", "Request failed"))
                        if isinstance(data, dict)
                        else "Request failed"
                    ),
                    "details": data,
                    "request_id": renderer_context["request"].request_id,
                },
            }
        else:
            body = {"success": True, "data": data}
        return super().render(body, accepted_media_type, renderer_context)
