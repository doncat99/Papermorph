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
    # Older Studio builds allowed a picture-book plan with no explicit cast
    # and even approved a generic "Narrative subjects" visual placeholder.
    # Run this after legacy inference so a missing cast cannot be silently
    # re-approved by the compatibility branch above on every read.
    plan = result.get("plan") if isinstance(result.get("plan"), dict) else {}
    visual = contract["artifacts"]["visualPackage"]
    package = visual.get("package") if isinstance(visual.get("package"), dict) else {}
    plan_characters = plan.get("characters") if isinstance(plan.get("characters"), list) else []
    visual_characters = package.get("characters") if isinstance(package.get("characters"), list) else []
    placeholders = {"narrative subjects", "story characters", "characters", "subjects"}
    visual_names = {
        item.get("name", "").strip().casefold()
        for item in visual_characters if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    expected_names = {
        item.get("name", "").strip().casefold()
        for item in plan_characters if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    invalid_picture_cast = (
        result.get("intake", {}).get("tier") == "picture"
        and isinstance(result.get("plan"), dict)
        and not expected_names
    )
    if invalid_picture_cast and result.get("job", {}).get("kind") != "cast":
        result["planApproved"] = False
        if result.get("plan"):
            contract["artifacts"]["storyPackage"].update({"status": "ready", "version": max(1, contract["artifacts"]["storyPackage"].get("version", 0))})
        visual.update({"status": "missing", "approvedAt": None, "error": "请先补全故事角色，再生成逐个人物的视觉设定。"})
        contract["stage"] = "story"
    elif (result.get("intake", {}).get("tier") == "picture"
          and expected_names
          and visual.get("status") in ("ready", "approved")
          and (any(name in placeholders for name in visual_names) or visual_names != expected_names)):
        # A stale visual cast is a system-owned regeneration task. Keep the
        # approved story intact; never send the creator back to edit a correct
        # story because its derived character package drifted.
        visual.update({"status": "missing", "approvedAt": None,
                       "error": "角色设定与已确认故事人物不一致，需要按故事重新生成。"})
        contract["stage"] = "visual"
    return result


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
    state = migrate(state)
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
    if any('scope' in rule for rule in package['cameraRules']) and len(package['cameraRules']) != 1:
        raise ValueError('全书只设置一套镜头偏好，具体镜头由分镜决定')
    for rule in package['cameraRules']:
        # Legacy chapter rules remain readable; new policies are explicitly shot-scoped.
        if 'scope' in rule:
            if rule['scope'] != 'per-shot' or any(not rule.get(field, '').strip() for field in ('framing', 'motion', 'transition', 'safeArea')):
                raise ValueError('镜头方向必须逐镜头决定，并包含景别、运镜、转场和安全区')
    characters = package['characters']
    names = [item['name'].strip() for item in characters]
    if any(name.casefold() in ('narrative subjects', 'story characters', 'characters', 'subjects') for name in names):
        raise ValueError('角色设定不能使用“故事人物”等通用占位名称')
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError('视觉包中的角色姓名不能重复')
    for item in characters:
        # Existing projects predate the explicit puppet selector; retain their
        # established Papermorph picture-book default when they are reopened.
        item.setdefault("puppetType", "figurePuppet")
        if item["puppetType"] not in PUPPET_TYPES:
            raise ValueError("角色制作类型无效")
        item.setdefault("designStatus", "pending")
        if item["designStatus"] not in ("pending", "changes_requested", "approved"):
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


def can_enter(stage, contract):
    """Return whether the next production gate has its prerequisites."""
    artifacts = contract.get("artifacts", {})
    required = {
        "story": ("understanding", ("pending", "ready", "approved")),
        "visual": ("storyPackage", ("approved",)),
        "storyboard": ("visualPackage", ("approved",)),
        "animatic": ("storyboard", ("approved",)),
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
