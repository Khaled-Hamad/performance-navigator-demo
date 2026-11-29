from asgiref.sync import sync_to_async
from django.core.handlers.asgi import ASGIRequest
from whitenoise.middleware import WhiteNoiseMiddleware


class StaticMiddleware(WhiteNoiseMiddleware):
    @staticmethod
    def serve(static_file, request):
        response = WhiteNoiseMiddleware.serve(static_file, request)
        stream = response.file_to_stream
        if isinstance(request, ASGIRequest):

            async def chunks():
                if stream is not None:
                    while chunk := await sync_to_async(stream.read, thread_sensitive=True)(
                        response.block_size
                    ):
                        yield chunk

            response.streaming_content = chunks()
        return response
