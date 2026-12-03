"""Versioned Studio workflow contract.

The Studio UI is an adapter around Papermorph's production pipeline.  Keep the
intermediate artefacts explicit so a job cannot silently jump from intake to a
finished book without recording what was understood, approved, and reviewed.
"""

from copy import deepcopy


CONTRACT_VERSION = 2
STAGES = (
    "understanding",
    "story",
    "visual",
    "animatic",
    "production",
    "review",
    "delivery",
)


def blank_artifact(status="missing"):
    return {"status": status, "version": 0, "approvedAt": None, "updatedAt": None, "path": None, "inputFingerprint": None}


def new_contract():
    return {
        "version": CONTRACT_VERSION,
        "stage": "understanding",
        "artifacts": {
            "understanding": blank_artifact(),
            "storyPackage": blank_artifact(),
            "visualPackage": blank_artifact(),
            "soundPackage": blank_artifact(),
            "animatic": blank_artifact(),
            "productionManifest": blank_artifact(),
            "technicalReview": blank_artifact(),
            "directorReview": blank_artifact(),
            "revisionFindings": {"status": "missing", "items": [], "round": 0},
            "delivery": {"status": "missing", "formats": {}, "fingerprint": None},
        },
    }


def migrate(state):
    """Return a backward-compatible state with the explicit contract attached."""
    result = deepcopy(state) if isinstance(state, dict) else {}
    existing = result.get("contract") if isinstance(result.get("contract"), dict) else {}
    contract = new_contract()
    preserved_stage = existing.get("stage") if isinstance(existing.get("stage"), str) else None
    has_explicit_stage = preserved_stage in STAGES
    contract.update({k: existing[k] for k in ("version", "stage") if k in existing})
    for key, value in (existing.get("artifacts") or {}).items():
        if key in contract["artifacts"] and isinstance(value, dict):
            contract["artifacts"][key].update(value)
    result["contract"] = contract
    # Only infer a stage for legacy states that predate the explicit contract.
    # Once a contract has recorded a transition (for example visual -> animatic),
    # migration must preserve it across every read and write.
    if result.get("artifact") and not has_explicit_stage:
        contract["artifacts"]["productionManifest"].update({"status": "ready", "version": 1})
        contract["artifacts"]["technicalReview"].update({"status": "passed", "version": 1})
        # Legacy projects were produced before the explicit visual gate existed.
        # Preserve those completed books as approved visual packages while all
        # new production jobs still require an explicit visual approval.
        if contract["artifacts"]["visualPackage"].get("status") == "missing":
            contract["artifacts"]["visualPackage"].update({"status": "approved", "version": 1, "approvedAt": result.get("artifact", {}).get("createdAt")})
        contract["stage"] = "review"
    elif result.get("planApproved") and not has_explicit_stage:
        contract["artifacts"]["storyPackage"].update({"status": "approved", "version": 1})
        contract["stage"] = "visual"
    elif result.get("plan") and not has_explicit_stage:
        contract["artifacts"]["storyPackage"].update({"status": "ready", "version": 1})
        contract["stage"] = "story"
    return result


def validate(contract):
    if not isinstance(contract, dict) or contract.get("version") != CONTRACT_VERSION:
        raise ValueError("Unsupported Studio workflow contract")
    if contract.get("stage") not in STAGES:
        raise ValueError("Invalid Studio workflow stage")
    artifacts = contract.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("Workflow artefacts must be an object")
    required = ("understanding", "storyPackage", "visualPackage", "soundPackage", "animatic", "productionManifest", "technicalReview", "directorReview", "revisionFindings", "delivery")
    if any(key not in artifacts for key in required):
        raise ValueError("Workflow artefacts are incomplete")
    return contract


def set_artifact(state, name, status, **fields):
    state = migrate(state)
    if name not in state["contract"]["artifacts"]:
        raise ValueError("Unknown workflow artefact: " + name)
    item = state["contract"]["artifacts"][name]
    item["status"] = status
    item.update(fields)
    validate(state["contract"])
    return state


def validate_visual_package(package):
    """Validate the human-editable visual bible before it is persisted."""
    if not isinstance(package, dict):
        raise ValueError("视觉包必须是对象")
    required = ("style", "characters", "sets", "props", "cameraRules", "sound")
    if any(key not in package for key in required):
        raise ValueError("视觉包字段不完整")
    if any(not isinstance(package[key], str) or not package[key].strip() for key in ("style", "sound")):
        raise ValueError("视觉方向和声音方案不能为空")
    for key in ("characters", "sets", "props", "cameraRules"):
        value = package[key]
        if not isinstance(value, list) or not value:
            raise ValueError("视觉包的 %s 必须至少包含一项" % key)
        for item in value:
            if not isinstance(item, dict) or not isinstance(item.get("name") or item.get("shot"), str):
                raise ValueError("视觉包条目缺少名称")
            for field, field_value in item.items():
                if field == "layers":
                    if not isinstance(field_value, list) or any(not isinstance(layer, str) or not layer.strip() for layer in field_value):
                        raise ValueError("图层必须是非空文本列表")
                elif not isinstance(field_value, str):
                    raise ValueError("视觉包字段必须是文本")
    return deepcopy(package)


def can_enter(stage, contract):
    """Return whether the next production gate has its prerequisites."""
    artifacts = contract.get("artifacts", {})
    required = {
        "story": ("understanding", ("pending", "ready", "approved")),
        "visual": ("storyPackage", ("approved",)),
        "animatic": ("visualPackage", ("approved",)),
        "production": ("animatic", ("approved",)),
        "review": ("productionManifest", ("ready", "passed")),
        "delivery": ("directorReview", ("approved",)),
    }
    if stage not in required:
        return stage == "understanding"
    name, statuses = required[stage]
    return artifacts.get(name, {}).get("status") in statuses


def set_stage(state, stage):
    state = migrate(state)
    if stage not in STAGES:
        raise ValueError("Invalid Studio workflow stage")
    if not can_enter(stage, state["contract"]):
        raise ValueError("Workflow gate is not satisfied: " + stage)
    state["contract"]["stage"] = stage
    validate(state["contract"])
    return state
