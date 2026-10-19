from __future__ import annotations

from .models import RetrievedChunk


class PostgresVectorRetriever:
    def __init__(self, database_url: str, embedding_provider) -> None:
        self.database_url = database_url
        self.embedding_provider = embedding_provider
        self._connection = None

    def _connect(self):
        if self._connection is None or self._connection.closed:
            import psycopg

            self._connection = psycopg.connect(self.database_url, autocommit=True)
        return self._connection

    async def retrieve(self, meeting_id: str, question: str, limit: int = 8) -> list[RetrievedChunk]:
        vector = self.embedding_provider.embed([question])[0]
        literal = "[" + ",".join(str(float(value)) for value in vector) + "]"
        with self._connect().cursor() as cursor:
            cursor.execute(
                """
                SELECT source_id, chunk_text, 1 - (embedding <=> %s::vector) AS score
                FROM transcript_chunks WHERE meeting_id=%s ORDER BY embedding <=> %s::vector LIMIT %s
                """,
                (literal, meeting_id, literal, limit),
            )
            rows = cursor.fetchall()
        return [RetrievedChunk(tuple(row[0].split(",")), row[1], float(row[2])) for row in rows]
