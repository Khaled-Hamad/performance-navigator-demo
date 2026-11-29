import csv
from collections.abc import AsyncIterator

from asgiref.sync import sync_to_async
from django.http import StreamingHttpResponse

from teamscorecard.accounts.models import SecurityEvent


def safe_cell(value):
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text


class CsvSink:
    def write(self, value):
        return value


class BoundedExportResponse(StreamingHttpResponse):
    async def __aiter__(self):
        content = self.streaming_content
        if isinstance(content, AsyncIterator):
            async for chunk in content:
                yield chunk
            return
        iterator = iter(content)

        def batch():
            chunks, size = [], 0
            for _ in range(128):
                chunk = next(iterator, None)
                if chunk is None:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size >= 65536:
                    break
            return chunks

        while chunks := await sync_to_async(batch, thread_sensitive=True)():
            for chunk in chunks:
                yield chunk


def csv_response(user, name, headers, rows):
    writer = csv.writer(CsvSink())

    def content():
        yield writer.writerow([safe_cell(value) for value in headers])
        for row in rows:
            yield writer.writerow([safe_cell(value) for value in row])

    SecurityEvent.objects.create(user=user, event="export", detail={"resource": name})
    response = BoundedExportResponse(content(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
    return response
