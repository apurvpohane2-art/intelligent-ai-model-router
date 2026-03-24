MODES = {
    "free": {
        "cost": 0.7,
        "performance": 0.1,
        "reliability": 0.2,
    },
    "balanced": {
        "cost": 0.4,
        "performance": 0.2,
        "reliability": 0.4,
    },
    "performance": {
        "cost": 0.1,
        "performance": 0.45,
        "reliability": 0.45,
    },
}

DECISION_STATES = ["normal", "warning", "critical"]

TOKEN_BUDGET = 1000
used_tokens = 0

MODEL_USAGE = {
    "gpt-free": 0,
    "gemini-free": 0,
    "claude-paid": 0,
    "openai-real": 0,
    "gemini-real": 0,
}

MODEL_LIMITS = {
    "gpt-free": 50,
    "gemini-free": 50,
    "claude-paid": None,
    "openai-real": None,
    "gemini-real": None,
}

LAST_ROUTING_META = {
    "excluded_models": [],
    "selection_type": "normal_best_available",
    "available_models": [],
    "override_requested": None,
    "override_status": "not_requested",
    "override_reason": "",
}


def is_model_available(model_key: str) -> bool:
    limit = MODEL_LIMITS.get(model_key)

    if limit is None:
        return True

    return MODEL_USAGE.get(model_key, 0) < limit


def calculate_score(model_data: dict, mode: str) -> float:
    weights = MODES[mode]
    return round(
        weights["cost"] * model_data["cost_score"]
        + weights["performance"] * model_data["performance_score"]
        + weights["reliability"] * model_data["reliability_score"],
        2,
    )


def apply_decision_meter(model_key: str, base_score: float, state: str) -> float:
    if state == "warning" and "paid" in model_key:
        return round(base_score - 3, 2)

    if state == "critical":
        if "paid" in model_key:
            return -1

    return round(base_score, 2)


def select_best_model(models: dict, mode: str, state: str, manual_model: str = None):
    global LAST_ROUTING_META

    excluded_models = []
    available_models = [k for k in models.keys() if is_model_available(k)]

    LAST_ROUTING_META = {
        "excluded_models": [],
        "selection_type": "normal_best_available",
        "available_models": available_models,
        "override_requested": manual_model,
        "override_status": "not_requested",
        "override_reason": "",
    }

    if manual_model:
        if manual_model not in models:
            LAST_ROUTING_META["override_status"] = "invalid"
            LAST_ROUTING_META["override_reason"] = (
                f"Requested override model '{manual_model}' does not exist"
            )
        elif not is_model_available(manual_model):
            LAST_ROUTING_META["override_status"] = "unavailable"
            LAST_ROUTING_META["override_reason"] = (
                f"Requested override model '{manual_model}' is currently unavailable"
            )
            excluded_models.append(manual_model)
        else:
            base_score = calculate_score(models[manual_model], mode)
            adjusted_score = apply_decision_meter(manual_model, base_score, state)

            MODEL_USAGE[manual_model] += 10

            LAST_ROUTING_META = {
                "excluded_models": excluded_models,
                "selection_type": "manual_override",
                "available_models": available_models,
                "override_requested": manual_model,
                "override_status": "accepted",
                "override_reason": f"Requested override model '{manual_model}' was available and selected",
            }

            return manual_model, base_score, adjusted_score

    if state == "critical":
        available_models_dict = {
            k: v for k, v in models.items() if is_model_available(k)
        }

        for model_key in models.keys():
            if not is_model_available(model_key):
                if model_key not in excluded_models:
                    excluded_models.append(model_key)

        if not available_models_dict:
            raise Exception("No models available")

        cheapest_model = max(
            available_models_dict.items(), key=lambda item: item[1]["cost_score"]
        )

        model_key = cheapest_model[0]
        base_score = calculate_score(cheapest_model[1], mode)
        adjusted_score = apply_decision_meter(model_key, base_score, state)

        MODEL_USAGE[model_key] += 10

        selection_type = "critical_forced_cheapest"
        if manual_model:
            selection_type = "manual_override_fallback"

        LAST_ROUTING_META = {
            "excluded_models": excluded_models,
            "selection_type": selection_type,
            "available_models": available_models,
            "override_requested": manual_model,
            "override_status": LAST_ROUTING_META["override_status"],
            "override_reason": LAST_ROUTING_META["override_reason"],
        }

        return model_key, base_score, adjusted_score

    best_model = None
    best_base_score = -1
    best_adjusted_score = -1

    for model_key, model_data in models.items():
        if not is_model_available(model_key):
            if model_key not in excluded_models:
                excluded_models.append(model_key)
            continue

        base_score = calculate_score(model_data, mode)
        adjusted_score = apply_decision_meter(model_key, base_score, state)

        if adjusted_score > best_adjusted_score:
            best_model = model_key
            best_base_score = base_score
            best_adjusted_score = adjusted_score

    if best_model is None:
        raise Exception("All models exhausted")

    MODEL_USAGE[best_model] += 10

    selection_type = "normal_best_available"
    if excluded_models:
        selection_type = "fallback_after_exhaustion"
    if manual_model:
        selection_type = "manual_override_fallback"

    LAST_ROUTING_META = {
        "excluded_models": excluded_models,
        "selection_type": selection_type,
        "available_models": available_models,
        "override_requested": manual_model,
        "override_status": LAST_ROUTING_META["override_status"],
        "override_reason": LAST_ROUTING_META["override_reason"],
    }

    return best_model, best_base_score, best_adjusted_score


def estimate_tokens(text: str) -> int:
    words = len(text.split())
    return max(1, int(words * 1.3))


def get_alert_level(remaining_tokens: int, total_budget: int) -> str:
    percentage_left = (remaining_tokens / total_budget) * 100

    if percentage_left <= 20:
        return "critical"
    if percentage_left <= 50:
        return "warning"
    return "normal"


def preview_usage(prompt: str, expected_response: str) -> dict:
    global used_tokens

    input_tokens = estimate_tokens(prompt)
    output_tokens = estimate_tokens(expected_response)
    total_request_tokens = input_tokens + output_tokens

    projected_used_tokens = used_tokens + total_request_tokens
    projected_remaining_tokens = max(0, TOKEN_BUDGET - projected_used_tokens)
    projected_alert_level = get_alert_level(projected_remaining_tokens, TOKEN_BUDGET)

    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_request_tokens": total_request_tokens,
        "projected_used_tokens": projected_used_tokens,
        "projected_remaining_tokens": projected_remaining_tokens,
        "projected_alert_level": projected_alert_level,
    }


def commit_usage(preview_data: dict) -> dict:
    global used_tokens

    used_tokens = preview_data["projected_used_tokens"]

    return {
        "input_tokens": preview_data["input_tokens"],
        "output_tokens": preview_data["output_tokens"],
        "total_request_tokens": preview_data["total_request_tokens"],
        "used_tokens": preview_data["projected_used_tokens"],
        "remaining_tokens": preview_data["projected_remaining_tokens"],
        "token_budget": TOKEN_BUDGET,
        "alert_level": preview_data["projected_alert_level"],
    }


def get_routing_reason(mode: str, state: str, selected_model: str) -> list:
    reasons = []

    if mode == "free":
        reasons.append("Mode: Free -> prioritizes lowest cost above all else")
    elif mode == "balanced":
        reasons.append("Mode: Balanced -> balances cost efficiency with reliability")
    elif mode == "performance":
        reasons.append("Mode: Performance -> prioritizes strongest quality and reliability")

    if state == "normal":
        reasons.append("State: Normal -> standard scoring applied with no penalties")
    elif state == "warning":
        reasons.append("State: Warning -> expensive paid models were penalized to protect budget")
    elif state == "critical":
        reasons.append("State: Critical -> router forced the cheapest available model")

    override_requested = LAST_ROUTING_META.get("override_requested")
    override_status = LAST_ROUTING_META.get("override_status")
    override_reason = LAST_ROUTING_META.get("override_reason")

    if override_requested:
        reasons.append(f"Override Requested: {override_requested}")

        if override_status == "accepted":
            reasons.append(f"Override Applied: {override_reason}")
        elif override_status == "invalid":
            reasons.append(f"Override Rejected: {override_reason}")
        elif override_status == "unavailable":
            reasons.append(f"Override Rejected: {override_reason}")

    excluded_models = LAST_ROUTING_META.get("excluded_models", [])
    if excluded_models:
        for model in excluded_models:
            reasons.append(f"Excluded: {model} -> unavailable or exhausted")

    selection_type = LAST_ROUTING_META.get("selection_type", "normal_best_available")

    if selection_type == "manual_override":
        reasons.append("Selection: manual override was respected")
    elif selection_type == "manual_override_fallback":
        reasons.append("Fallback: override could not be used, so router selected the best available alternative")
    elif selection_type == "fallback_after_exhaustion":
        reasons.append("Fallback: one or more preferred models were unavailable, so router selected the next best available option")
    elif selection_type == "critical_forced_cheapest":
        reasons.append("Fallback: critical budget state overrode normal ranking and forced lowest-cost available routing")
    else:
        reasons.append("Selection: all available models were scored and ranked under current constraints")

    reasons.append(f"Selected: {selected_model} -> highest viable score among currently available models")

    return reasons


def update_context_file(
    prompt: str,
    selected_model: str,
    mode: str,
    state: str,
    base_score: float,
    adjusted_score: float,
    response: str,
    usage_data: dict,
    file_path: str = "context.md",
):
    override_requested = LAST_ROUTING_META.get("override_requested")
    override_status = LAST_ROUTING_META.get("override_status")
    override_reason = LAST_ROUTING_META.get("override_reason")

    content = f"""# LLM Router Context

## Latest Interaction
- User Prompt: {prompt}
- Selected Model: {selected_model}
- Mode: {mode}
- State: {state}
- Base Score: {base_score}
- Adjusted Score: {adjusted_score}
- Response Summary: {response[:80]}

## Manual Override
- Requested Override: {override_requested}
- Override Status: {override_status}
- Override Reason: {override_reason}

## Usage Meter
- Input Tokens: {usage_data['input_tokens']}
- Output Tokens: {usage_data['output_tokens']}
- Total Request Tokens: {usage_data['total_request_tokens']}
- Used Tokens: {usage_data['used_tokens']}
- Remaining Tokens: {usage_data['remaining_tokens']}
- Token Budget: {usage_data['token_budget']}
- Alert Level: {usage_data['alert_level']}

## System State
- Current Mode: {mode}
- Current Decision State: {state}
- Last Selected Model: {selected_model}
"""

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)