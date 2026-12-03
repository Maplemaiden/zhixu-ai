import base64
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import llm, rag
from app.services.classify import classify_question
from app.services.lesson_reading import get_lesson_reading, method_id_for_source
from app.services.step_cards import (
    SECTION_LABELS,
    format_card_for_prompt,
    get_step_card,
)

router = APIRouter(prefix="/teach", tags=["teach"])

_DATA_URL_RE = re.compile(
    r"^data:(image/(?:jpeg|jpg|png|webp|gif));base64,(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_DEFAULT_IMAGE_QUESTION = (
    "请结合《决策理论与方法》课程，解读这张图里的内容（课件截图、手写题、表格均可），"
    "说明关键概念与解题思路；看不清的地方请明确指出，不要编造数字。"
)


class ChatTurn(BaseModel):
    role: str
    text: str = ""


class AskBody(BaseModel):
    question: str = Field(default="", max_length=2000)
    method_id: str = "expected_value"
    section: int | None = Field(default=None, ge=0, le=3)
    section_label: str | None = None
    history: list[ChatTurn] = Field(default_factory=list)
    # data URL 或纯 base64；配 image_mime 时可用纯 base64
    image_base64: str | None = Field(default=None, max_length=7_000_000)
    image_mime: str | None = Field(default=None, max_length=64)


def _normalize_ask_image(raw: str | None, mime_hint: str | None) -> tuple[str, str] | None:
    """返回 (mime, data_url)。无效则 None。"""
    s = (raw or "").strip()
    if not s:
        return None
    m = _DATA_URL_RE.match(s)
    if m:
        mime = m.group(1).lower().replace("image/jpg", "image/jpeg")
        b64 = re.sub(r"\s+", "", m.group(2))
    else:
        mime = (mime_hint or "image/jpeg").strip().lower().replace("image/jpg", "image/jpeg")
        if mime not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
            raise HTTPException(status_code=400, detail="仅支持 JPEG / PNG / WebP / GIF")
        b64 = re.sub(r"\s+", "", s)
    try:
        raw_bytes = base64.b64decode(b64, validate=False)
    except Exception as e:
        raise HTTPException(status_code=400, detail="图片编码无效") from e
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="图片为空")
    if len(raw_bytes) > 4 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片过大，请压缩到 4MB 以内")
    return mime, f"data:{mime};base64,{b64}"


class ClassifyBody(BaseModel):
    question: str = Field(..., min_length=1)


@router.get("/step_card/{method_id}")
def step_card(method_id: str):
    card = get_step_card(method_id)
    if not card:
        return {"ok": False, "detail": "未知方法"}
    return {"ok": True, "card": card}


@router.get("/reading/{method_id}")
def reading(method_id: str):
    """讲解页正文：从课程知识 md 抽取，而不是只显示步骤提纲。"""
    card = get_step_card(method_id)
    if not card:
        return {"ok": False, "detail": "未知方法", "sections": []}
    data = get_lesson_reading(method_id)
    return {"ok": True, **data}


@router.post("/classify")
def classify(body: ClassifyBody):
    return classify_question(body.question)


def _build_system(card: dict | None, section: int | None, section_label: str | None) -> str:
    label = section_label or (SECTION_LABELS.get(section) if section is not None else None)
    parts = [
        "你是《决策理论与方法》课程助教。",
        "只依据给定课程资料与步骤卡讲解；符号与步骤必须与步骤卡一致，禁止另造记号。",
        "凡出现公式，必须使用 LaTeX：行内用 $...$，独立式用 $$...$$。",
        "禁止写成 E(ai)=sum 这类伪代码；优先引用步骤卡中的标准公式模板。",
        "若学生说「这一步 / 这里 / 刚才」，默认指当前学习段对应内容，结合步骤卡解释。",
        "资料检索不足时：先用步骤卡能回答的部分（符号表、标准步骤、公式），再说明缺哪段教材细节；不要整段空拒。",
        "不要编造课程资料中没有的数值；回答末尾列出引用的来源文件名。",
        "若学生附带图片：先读图中的文字、表格与结构，再结合课程资料讲解；"
        "看不清或被裁切的内容要说明，禁止脑补数字；决策现场相关数字仍只信程序结果摘要。",
    ]
    if label in ("决策现场", "实验台"):
        parts.append(
            "学生正在决策现场：若问题中附带「调整前/调整后」程序验算结果，"
            "解释时必须原样引用这些数字与最优方案，禁止重新口算或改写。"
        )
    elif label == "案例" or section == 1:
        parts.append(
            "学生正在看本讲案例说明：结合案例要素与教材规则讲解；"
            "不要编造未给出的数值，也不要假装这里有程序调参。"
        )
    if card:
        if label:
            parts.append(f"当前学习段：{label}" + (f"（第 {section + 1} 段）" if section is not None else ""))
        parts.append("当前方法步骤卡：\n" + format_card_for_prompt(card))
    else:
        parts.append(
            "本次是全课程答疑，不限定某一讲或某一个知识点。"
            "根据问题在全课资料中作答；不要假设学生正在学习某一个固定方法。"
        )
    return "\n".join(parts)


@router.post("/ask")
def ask(body: AskBody):
    question = (body.question or "").strip()
    image = _normalize_ask_image(body.image_base64, body.image_mime)
    if not question and not image:
        raise HTTPException(status_code=400, detail="请输入问题或上传一张图片")
    if not question and image:
        question = _DEFAULT_IMAGE_QUESTION
    method_id = (body.method_id or "").strip()
    # 空或 course：全课答疑，不挂某一讲的步骤卡
    card = None if method_id in ("", "course") else get_step_card(method_id)
    # 检索时附带方法关键词与最近一轮上下文，减轻「这一步/再举个例子」等指代导致的零命中
    recent_user = ""
    for turn in reversed(body.history or []):
        if turn.role == "user" and turn.text.strip():
            recent_user = turn.text.strip()[:120]
            break
    query = question
    if image and (not body.question or not body.question.strip()):
        query = f"{question} 课件 截图 决策表 公式"
    if len(question) <= 12 and recent_user:
        query = f"{recent_user} {question}"
    if card and card.get("title"):
        query = f"{query} {card['title']}"
    hits = rag.retrieve(query)
    context = "\n\n---\n\n".join(
        f"来源：{h['source']}\n标题：{h['title']}\n{h['text'][:1200]}" for h in hits
    ) or "（未检索到足够课程片段；请优先依据步骤卡作答）"

    msgs: list[dict] = [
        {"role": "system", "content": _build_system(card, body.section, body.section_label)},
    ]
    for turn in (body.history or [])[-6:]:
        role = "assistant" if turn.role == "assistant" else "user" if turn.role == "user" else ""
        txt = (turn.text or "").strip()
        if role and txt:
            msgs.append({"role": role, "content": txt[:600]})
    text_block = f"课程资料：\n{context}\n\n学生问题：{question}"
    if image:
        _mime, data_url = image
        msgs.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": text_block},
                    {
                        "type": "image_url",
                        "image_url": {"url": data_url, "detail": "high"},
                    },
                ],
            }
        )
    else:
        msgs.append({"role": "user", "content": text_block})

    answer = llm.chat(msgs)

    def _source_item(h: dict) -> dict:
        text = str(h.get("text") or "")
        snippet = " ".join(text.split())[:140]
        return {
            "source": h["source"],
            "title": h["title"],
            "method_id": method_id_for_source(h.get("source") or ""),
            "snippet": snippet,
        }

    return {
        "answer": answer,
        "sources": [_source_item(h) for h in hits],
        "step_card": card,
    }
