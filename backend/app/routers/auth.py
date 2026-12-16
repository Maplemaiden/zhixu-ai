"""账号相关 HTTP 接口（后端 API，不是登录页 UI）。

登录页外皮在前端：`frontend/src/views/LoginView.vue`（白卡、表单、演示账号按钮）。
用户在页面点「登录」后，浏览器会请求本文件里的接口，例如 POST /auth/login。

本文件只负责：收请求 → 校验字段 → 调 user_db → 返回 JSON。
真正存账号 / 发 token 在 `app/services/user_db.py`。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.deps import get_bearer_token, require_user
from app.services import user_db

# APIRouter = 一组接口的「分组路由器」
# prefix="/auth" → 下面所有路径都会自动加前缀，如 /login 实际是 /auth/login
# tags=["auth"]  → 只影响 /docs 文档里的分组名，不影响真实 URL
# main.py 里用 app.include_router(auth.router) 把这组接口挂到总应用上
router = APIRouter(prefix="/auth", tags=["auth"])


# ---------- 请求体形状（Pydantic）：FastAPI 自动校验 JSON ----------

class LoginBody(BaseModel):
    """POST /auth/login 的 body，例如 {"username":"demo","password":"demo123"}"""
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class RegisterBody(BaseModel):
    """POST /auth/register 的 body"""
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(default="", max_length=64)


# ---------- 接口：@router.方法("子路径") 把函数注册成 HTTP 路由 ----------
# 读法：@router.post("/login") = 「当收到 POST /auth/login 时，调用下面这个函数」
# 同类还有 @router.get / @router.delete 等，对应 HTTP 动词。


@router.post("/login")
def login(body: LoginBody):
    """登录：校验账号密码 → 发 token，前端以后请求带 Authorization: Bearer <token>。"""
    user = user_db.authenticate(body.username, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = user_db.create_token(user["id"])
    return {"token": token, "user": user}


@router.post("/register")
def register(body: RegisterBody):
    """注册：写入 SQLite 用户表，并立刻发 token（注册即登录）。"""
    try:
        user = user_db.register_user(body.username, body.password, body.display_name)
    except ValueError as e:
        # 例如用户名已存在 → 400
        raise HTTPException(status_code=400, detail=str(e)) from e
    token = user_db.create_token(user["id"])
    return {"token": token, "user": user}


@router.get("/me")
def me(user=Depends(require_user)):
    """查当前登录用户。Depends(require_user) 会先解析 Header 里的 Bearer token，
    无效则直接 401，进不到本函数。"""
    return {"user": user}


@router.post("/logout")
def logout(authorization: str | None = Header(default=None)):
    """登出：从 Header 取出 token 并作废；没有 token 也返回 ok（幂等）。"""
    token = get_bearer_token(authorization)
    if token:
        user_db.revoke_token(token)
    return {"ok": True}


@router.get("/demo_accounts")
def demo_accounts():
    """演示用账号提示（明文口令，仅方便登录页一键填入；不含库里的密码哈希）。"""
    return {
        "accounts": [
            {"username": u["username"], "password": u["password"], "display_name": u["display_name"]}
            for u in user_db.DEMO_USERS
        ],
        "tags": user_db.TAG_PRESETS,
    }
