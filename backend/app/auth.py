import hashlib
import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, ConfigDict, Field
from typing import Annotated
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from .database import get_engine, settings

router = APIRouter(prefix='/api/auth', tags=['회원'])
# Argon2Hasher defaults to Argon2id; keep the storage algorithm explicit.
password_hash = PasswordHash((Argon2Hasher(),))
DUMMY_HASH = password_hash.hash(secrets.token_urlsafe(32))
COOKIE = 'session_token'
PUBLIC = 'id, login_id, display_name, email, phone, role, active, created_at, registration_source'
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
NewPassword = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)]

def fail(status, code, message, field=None):
    detail = {'code': code, 'message': message}
    if field: detail['field'] = field
    raise HTTPException(status, detail)

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def normalize_login_id(login_id):
    return login_id.strip()

def origin(request: Request):
    if request.headers.get('origin') != 'http://localhost:5173':
        fail(403, 'ORIGIN_INVALID', '허용되지 않은 요청 출처입니다')

def current(request: Request):
    token = request.cookies.get(COOKIE)
    if not token: fail(401, 'AUTH_REQUIRED', '로그인이 필요합니다')
    with get_engine().connect() as conn:
        row = conn.execute(text('SELECT u.*, s.token_hash, s.csrf_token FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=:t AND s.revoked_at IS NULL AND s.expires_at>NOW() AND u.active=1'), {'t':digest(token)}).mappings().first()
    if not row: fail(401, 'AUTH_REQUIRED', '로그인이 필요합니다')
    return dict(row)

def analysis_user(request: Request):
    return current(request) if COOKIE in request.cookies else None

def csrf(request: Request, user=Depends(current)):
    if not secrets.compare_digest(request.headers.get('X-CSRF-Token','').encode(), user['csrf_token'].encode()):
        fail(403, 'CSRF_INVALID', '요청 보안 토큰을 확인하세요')
    return user

def public(user):
    return {k:user[k] for k in PUBLIC.split(', ')}

class Profile(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    display_name: str = Field(max_length=100)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)

class Register(Profile):
    login_id: str = Field(max_length=64)
    password: NewPassword
    password_confirm: NewPassword

class Login(BaseModel):
    login_id: str = Field(max_length=64)
    password: str = Field(min_length=1)

class ChangePassword(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: NewPassword
    password_confirm: NewPassword

def profile_values(body):
    name = body.display_name.strip()
    phone = re.sub(r'[\s-]', '', body.phone or '')
    if not name: fail(400,'INVALID_INPUT','표시 이름을 입력하세요','display_name')
    if phone and not re.fullmatch(r'[0-9]{10,11}',phone): fail(400,'INVALID_INPUT','휴대전화 번호는 숫자 10~11자리입니다','phone')
    return dict(display_name=name,email=str(body.email).strip().lower(),phone=phone or None)

def confirm(a,b):
    if a != b: fail(400,'INVALID_INPUT','비밀번호 확인이 일치하지 않습니다','password_confirm')

def registration_values(body: Register):
    values=profile_values(body)
    login_id=normalize_login_id(body.login_id)
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,64}',login_id): fail(400,'INVALID_INPUT','아이디는 영문·숫자·_.- 3~64자입니다','login_id')
    confirm(body.password,body.password_confirm)
    return dict(values, login_id=login_id, password_hash=password_hash.hash(body.password))

def insert_member(conn, values, *, manager_id=None, source='self'):
    for field in ('login_id', 'email'):
        if conn.execute(text(f'SELECT id FROM users WHERE {field}=:v'), {'v':values[field]}).first():
            fail(409,'DUPLICATE','이미 사용 중인 값입니다',field)
    columns = 'login_id,display_name,email,phone,password_hash,role,registration_source'
    params = ":login_id,:display_name,:email,:phone,:password_hash,'user',:source"
    if manager_id is not None:
        columns += ',manager_id'
        params += ',:manager_id'
    return conn.execute(text(f'INSERT INTO users({columns}) VALUES({params})'),
                        dict(values, source=source, manager_id=manager_id)).lastrowid

@router.post('/register', status_code=201, dependencies=[Depends(origin)])
def register(body: Register):
    values = registration_values(body)
    try:
        with get_engine().begin() as conn:
            insert_member(conn, values)
    except IntegrityError: fail(409,'DUPLICATE','아이디 또는 이메일이 이미 사용 중입니다')
    return {'message':'회원가입 완료'}

@router.post('/login', dependencies=[Depends(origin)])
def login(body: Login, request: Request, response: Response):
    with get_engine().begin() as conn:
        user=conn.execute(text('SELECT * FROM users WHERE login_id=:v'),{'v':normalize_login_id(body.login_id)}).mappings().first()
        valid=password_hash.verify(body.password,user['password_hash'] if user else DUMMY_HASH)
        if not user or not valid or not user['active']: fail(401,'LOGIN_FAILED','아이디 또는 비밀번호를 확인하세요')
        old=request.cookies.get(COOKIE)
        if old: conn.execute(text('UPDATE sessions SET revoked_at=NOW() WHERE token_hash=:t'),{'t':digest(old)})
        token=secrets.token_urlsafe(32)
        conn.execute(text('INSERT INTO sessions(token_hash,user_id,csrf_token,expires_at) VALUES(:t,:u,:c,DATE_ADD(NOW(),INTERVAL 8 HOUR))'),{'t':digest(token),'u':user['id'],'c':secrets.token_urlsafe(32)})
    response.set_cookie(COOKIE,token,max_age=28800,httponly=True,samesite='lax',secure=settings.cookie_secure,path='/api')
    response.headers['Cache-Control']='no-store'
    return public(user)

@router.get('/me')
def me(response: Response,user=Depends(current)):
    response.headers['Cache-Control']='no-store'
    return public(user)

@router.get('/csrf')
def get_csrf(response: Response,user=Depends(current)):
    response.headers['Cache-Control']='no-store'
    return {'csrf_token':user['csrf_token']}

@router.post('/logout')
def logout(response: Response,user=Depends(csrf)):
    with get_engine().begin() as conn:
        conn.execute(text('UPDATE sessions SET revoked_at=NOW() WHERE token_hash=:t'),{'t':user['token_hash']})
    response.delete_cookie(COOKIE,path='/api',httponly=True,samesite='lax',secure=settings.cookie_secure)
    return {'message':'로그아웃 완료'}

@router.patch('/me')
def update(body: Profile,user=Depends(csrf)):
    values=profile_values(body)
    try:
        with get_engine().begin() as conn:
            conn.execute(text('UPDATE users SET display_name=:display_name,email=:email,phone=:phone WHERE id=:id'),dict(values,id=user['id']))
            row=conn.execute(text('SELECT '+PUBLIC+' FROM users WHERE id=:id'),{'id':user['id']}).mappings().one()
    except IntegrityError: fail(409,'DUPLICATE','이미 사용 중인 이메일입니다','email')
    return dict(row)

@router.post('/password')
def change_password(body: ChangePassword,user=Depends(csrf)):
    confirm(body.new_password,body.password_confirm)
    with get_engine().begin() as conn:
        row=conn.execute(text('SELECT password_hash FROM users WHERE id=:id FOR UPDATE'),{'id':user['id']}).scalar_one()
        if not password_hash.verify(body.current_password,row): fail(400,'INVALID_INPUT','현재 비밀번호가 일치하지 않습니다','current_password')
        conn.execute(text('UPDATE users SET password_hash=:p WHERE id=:id'),{'p':password_hash.hash(body.new_password),'id':user['id']})
        conn.execute(text('UPDATE sessions SET revoked_at=NOW() WHERE user_id=:id AND token_hash<>:t AND revoked_at IS NULL'),{'id':user['id'],'t':user['token_hash']})
    return {'message':'비밀번호 변경 완료'}
