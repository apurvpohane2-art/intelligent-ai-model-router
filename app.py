from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from models import MODELS, generate_fake_response
from router import (
    MODES,
    select_best_model,
    update_context_file,
    preview_usage,
    commit_usage,
    get_routing_reason,
    MODEL_USAGE,
    MODEL_LIMITS,
    is_model_available,
)

import router

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    prompt: str
    mode: str
    manual_model: str | None = None


@app.get("/")
def serve_index():
    return FileResponse("index.html")


@app.post("/reset")
def reset_system():
    router.used_tokens = 0

    for model in MODEL_USAGE:
        MODEL_USAGE[model] = 0

    router.LAST_ROUTING_META = {
        "excluded_models": [],
        "selection_type": "normal_best_available",
        "available_models": [],
        "override_requested": None,
        "override_status": "not_requested",
        "override_reason": "",
    }

    return {"status": "reset successful"}


@app.get("/models")
def get_models():
    return MODELS


@app.get("/modes")
def get_modes():
    return MODES


@app.get("/context")
def get_context():
    with open("context.md", "r", encoding="utf-8") as file:
        return {"context": file.read()}


def get_model_status():
    status = {}

    for model in MODEL_USAGE:
        usage = MODEL_USAGE[model]
        limit = MODEL_LIMITS[model]

        status[model] = {
            "used": usage,
            "limit": limit,
            "available": is_model_available(model),
        }

    return status


@app.post("/chat")
def chat(request: ChatRequest):
    if request.mode not in MODES:
        return {"error": "Invalid mode selected"}

    manual_model = None
    if request.manual_model:
        manual_model = request.manual_model.strip()
        if manual_model == "":
            manual_model = None

    preview_response = f"Preview response for: {request.prompt}"
    preview_data = preview_usage(request.prompt, preview_response)

    derived_state = preview_data["projected_alert_level"]

    selected_model, base_score, adjusted_score = select_best_model(
        MODELS,
        request.mode,
        derived_state,
        manual_model=manual_model,
    )

    routing_reason = get_routing_reason(
        request.mode,
        derived_state,
        selected_model
    )

    response = generate_fake_response(selected_model, request.prompt)

    final_preview = preview_usage(request.prompt, response)
    final_usage = commit_usage(final_preview)

    update_context_file(
        prompt=request.prompt,
        selected_model=selected_model,
        mode=request.mode,
        state=derived_state,
        base_score=base_score,
        adjusted_score=adjusted_score,
        response=response,
        usage_data=final_usage,
    )

    return {
        "mode": request.mode,
        "manual_model": manual_model,
        "derived_state": derived_state,
        "selected_model": selected_model,
        "base_score": base_score,
        "adjusted_score": adjusted_score,
        "routing_reason": routing_reason,
        "user_prompt": request.prompt,
        "response": response,
        "usage": final_usage,
        "model_status": get_model_status(),
    }