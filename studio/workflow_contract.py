"""Versioned Studio workflow contract.

The Studio UI is an adapter around Papermorph's production pipeline.  Keep the
intermediate artefacts explicit so a job cannot silently jump from intake to a
finished book without recording what was understood, approved, and reviewed.
"""

from copy import deepcopy
import re


CONTRACT_VERSION = 2
PUPPET_TYPES = ("figurePuppet", "kidPuppet", "beast", "bitmap", "lifted")
STAGES = (
    "understanding",
    "story",
    "visual",
    "storyboard",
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
            "storyboard": blank_artifact(),
            "soundPackage": blank_artifact(),
            "animatic": blank_artifact(),
            "productionManifest": blank_artifact(),
            "technicalReview": blank_artifact(),
            "directorReview": blank_artifact(),
            "revisionFindings": {"status": "missing", "items": [], "round": 0},
            "delivery": {"status": "missing", "formats": {}, "fingerprint": None},
        },
    }


def require_current_state(state):
    """Accept only state written with the current explicit contract."""
    if not isinstance(state, dict):
        raise ValueError("Workflow state must be an object")
    contract = state.get("contract")
    if not isinstance(contract, dict) or contract.get("version") != CONTRACT_VERSION:
        raise ValueError("Unsupported or legacy Studio workflow state; restart from a new project")
    validate(contract)
    return state


def validate(contract):
    if not isinstance(contract, dict) or contract.get("version") != CONTRACT_VERSION:
        raise ValueError("Unsupported Studio workflow contract")
    if contract.get("stage") not in STAGES:
        raise ValueError("Invalid Studio workflow stage")
    artifacts = contract.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("Workflow artefacts must be an object")
    required = ("understanding", "storyPackage", "visualPackage", "storyboard", "soundPackage", "animatic", "productionManifest", "technicalReview", "directorReview", "revisionFindings", "delivery")
    if any(key not in artifacts for key in required):
        raise ValueError("Workflow artefacts are incomplete")
    return contract


def set_artifact(state, name, status, **fields):
    state = require_current_state(state)
    if name not in state["contract"]["artifacts"]:
        raise ValueError("Unknown workflow artefact: " + name)
    item = state["contract"]["artifacts"][name]
    item["status"] = status
    item.update(fields)
    validate(state["contract"])
    return state


def validate_visual_package(package, expected_characters=None):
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
        if not isinstance(value, list) or (not value and key != "characters"):
            raise ValueError("视觉包的 %s 必须至少包含一项" % key)
        for item in value:
            if not isinstance(item, dict) or not isinstance(item.get("name") or item.get("shot"), str):
                raise ValueError("视觉包条目缺少名称")
            for field, field_value in item.items():
                if field == "layers":
                    if not isinstance(field_value, list) or any(not isinstance(layer, str) or not layer.strip() for layer in field_value):
                        raise ValueError("图层必须是非空文本列表")
                elif field == "conceptCandidates":
                    if not isinstance(field_value, list) or len(field_value) > 12 or any(not isinstance(image_id, str) or not re.fullmatch(r"[0-9a-f]{32}", image_id) for image_id in field_value):
                        raise ValueError("角色形象候选列表无效")
                elif field == "puppetType":
                    if field_value not in PUPPET_TYPES:
                        raise ValueError("角色制作类型无效")
                elif not isinstance(field_value, str):
                    raise ValueError("视觉包字段必须是文本")
    if len(package['cameraRules']) != 1:
        raise ValueError('全书必须使用一套镜头偏好，具体镜头由分镜决定')
    rule = package['cameraRules'][0]
    if (rule.get('scope') != 'per-shot'
            or any(not isinstance(rule.get(field), str) or not rule[field].strip()
                   for field in ('framing', 'motion', 'transition', 'safeArea'))):
        raise ValueError('镜头规则必须使用 per-shot 决策，并明确景别、运镜、转场和安全区')
    characters = package['characters']
    names = [item['name'].strip() for item in characters]
    if any(name.casefold() in ('narrative subjects', 'story characters', 'characters', 'subjects') for name in names):
        raise ValueError('角色设定不能使用“故事人物”等通用占位名称')
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError('视觉包中的角色姓名不能重复')
    for item in characters:
        if item.get("puppetType") not in PUPPET_TYPES:
            raise ValueError("角色制作类型无效")
        if item.get("designStatus") not in ("pending", "changes_requested", "approved"):
            raise ValueError("角色定型状态无效")
        if "designFeedback" in item and (not isinstance(item["designFeedback"], str) or len(item["designFeedback"]) > 5000):
            raise ValueError("角色修改建议无效")
        if any(not isinstance(item.get(field), str) or not item[field].strip() for field in ('design', 'appearance', 'frontView', 'sideView', 'palette', 'costume', 'continuity')):
            raise ValueError('每个角色都需要造型方向、外观、正侧面、配色、服装和连续性设定')
        if item.get('selectedConcept') and item['selectedConcept'] not in item.get('conceptCandidates', []):
            raise ValueError('已选角色形象必须来自当前候选图')
    if expected_characters is not None:
        expected = [item['name'].strip() for item in expected_characters]
        if {name.casefold() for name in names} != {name.casefold() for name in expected}:
            missing = [name for name in expected if name.casefold() not in {item.casefold() for item in names}]
            extra = [name for name in names if name.casefold() not in {item.casefold() for item in expected}]
            raise ValueError('角色设定必须逐个对应故事包：' + ('缺少 ' + '、'.join(missing) if missing else '') + (' 多出 ' + '、'.join(extra) if extra else ''))
    return deepcopy(package)


def stage_access(state):
    """Return the single authoritative UI gate map for the current project."""
    state = state if isinstance(state, dict) else {}
    contract = state.get("contract") if isinstance(state.get("contract"), dict) else {}
    artifacts = contract.get("artifacts") if isinstance(contract.get("artifacts"), dict) else {}
    status = lambda name: (artifacts.get(name) or {}).get("status")
    plan = state.get("plan") if isinstance(state.get("plan"), dict) else None
    tier = (state.get("intake") or {}).get("tier")
    visual = artifacts.get("visualPackage") or {}
    cast = ((visual.get("package") or {}).get("characters") or []) if isinstance(visual.get("package"), dict) else []
    cast_confirmed = tier != "picture" or bool(cast) and all(
        item.get("designStatus") == "approved" and item.get("selectedConcept")
        for item in cast if isinstance(item, dict)
    ) and all(isinstance(item, dict) for item in cast)
    artifact_current = bool(state.get("artifact")) and not state.get("artifactStale")
    production_complete = artifact_current and (state.get("job") or {}).get("status") == "succeeded"
    director_approved = (state.get("artifactApproved") is True
                         and status("directorReview") == "approved")

    cast_approved = state.get("castApproved") is True and cast_confirmed
    gates = {
        "intake": (True, None),
        "plan": (bool(plan) or status("storyPackage") in ("ready", "approved"), "intake"),
        "cast": (state.get("planApproved") is True, "plan"),
        "visual": (state.get("planApproved") is True and cast_approved, "cast"),
        "animatic": (status("visualPackage") == "approved", "visual"),
        "production": (status("animatic") == "approved", "animatic"),
        "review": (production_complete, "production"),
        "delivery": (director_approved, "review"),
    }

    # Keep the active/recovery step reachable, while every later step remains
    # closed until its prerequisite is actually complete.
    current = {
        "understanding": "intake", "story": "plan", "visual": "cast",
        "storyboard": "animatic", "animatic": "animatic",
        "production": "production", "review": "review", "delivery": "delivery",
    }.get(contract.get("stage"))
    job = state.get("job") or {}
    recovery = {
        "plan": "plan", "cast": "cast", "cast-designs": "cast",
        "visual": "visual", "storyboard": "animatic",
        "produce": "production", "revise": "production",
        "continue": "production", "verify": "review",
    }.get(job.get("kind"))
    if job.get("status") in ("running", "failed", "interrupted", "cancelled"):
        current = recovery or current
    if contract.get("stage") == "visual" and cast_approved:
        current = "visual"
    if state.get("planApproved") and not cast_approved:
        current = "cast"

    result = {}
    for stage, (ready, blocked_by) in gates.items():
        allowed = ready or stage in ("intake", current)
        result[stage] = {"allowed": bool(allowed), "blockedBy": None if allowed else blocked_by}
    return result


def can_enter(stage, contract):
    """Compatibility-free gate check using the complete workflow state."""
    state = contract if isinstance(contract, dict) and "contract" in contract else {"contract": contract}
    ui_stage = {
        "understanding": "intake", "story": "plan", "visual": "visual",
        "storyboard": "animatic", "animatic": "animatic",
    }.get(stage, stage)
    return bool(stage_access(state).get(ui_stage, {}).get("allowed"))


def set_stage(state, stage):
    state = require_current_state(state)
    if stage not in STAGES:
        raise ValueError("Invalid Studio workflow stage")
    if not can_enter(stage, state):
        raise ValueError("Workflow gate is not satisfied: " + stage)
    state["contract"]["stage"] = stage
    validate(state["contract"])
    return state
