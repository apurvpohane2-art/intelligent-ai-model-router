MODELS = {
    "gpt-free": {
        "name": "GPT Free",
        "cost_score": 9.5,
        "performance_score": 7.0,
        "reliability_score": 7.2,
    },
    "gemini-free": {
        "name": "Gemini Free",
        "cost_score": 9.2,
        "performance_score": 7.8,
        "reliability_score": 7.6,
    },
    "claude-paid": {
        "name": "Claude Paid",
        "cost_score": 4.0,
        "performance_score": 9.4,
        "reliability_score": 9.3,
    },
    "openai-real": {
        "name": "OpenAI Real",
        "cost_score": 5.0,
        "performance_score": 9.5,
        "reliability_score": 9.4,
    },
    "gemini-real": {
        "name": "Gemini Real",
        "cost_score": 5.5,
        "performance_score": 9.1,
        "reliability_score": 9.0,
    },
}


def generate_fake_response(model_name: str, prompt: str) -> str:
    return f"[{model_name}] Answer for: {prompt}"