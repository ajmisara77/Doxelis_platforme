from types import SimpleNamespace

from google.genai import errors

from app.chat import rag


def test_answer_question_retries_transient_server_errors(monkeypatch):
    calls = 0
    waits = []
    client = SimpleNamespace(models=None)

    class Models:
        def generate_content(self, **kwargs):
            nonlocal calls
            calls += 1
            if calls < 5:
                raise errors.ServerError(503, {"error": {"message": "temporary"}})
            return SimpleNamespace(text="Réponse")

    client.models = Models()
    monkeypatch.setattr(
        rag,
        "hybrid_search",
        lambda *args, **kwargs: [
            SimpleNamespace(
                document_title="Contrat",
                company_name="Société",
                section="Article 1",
                content="Texte",
            )
        ],
    )
    monkeypatch.setattr(rag.genai, "Client", lambda **kwargs: client)
    monkeypatch.setattr(rag.time, "sleep", waits.append)

    result = rag.answer_question(None, "Question")

    assert result.answer == "Réponse"
    assert calls == 5
    assert waits == [1, 2, 4, 8]
