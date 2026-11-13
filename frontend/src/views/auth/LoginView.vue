<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import {
  useRoute,
  useRouter,
} from 'vue-router'

import { useMessage } from '@/composables/useMessage'
import {
  getApiErrorMessage,
  getApiFieldErrors,
} from '@/api/error'
import {
  login,
  register,
} from '@/modules/auth/api'
import { saveTokens } from '@/modules/auth/token'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { usePermissionStore } from '@/stores/permission'

// ============ 登录页类型 ============
type AuthMode = 'login' | 'request'
type PasswordField = 'login' | 'request' | 'confirm'

interface LoginForm {
  username: string
  password: string
}

interface RequestForm {
  username: string
  email: string
  password: string
  passwordConfirm: string
}

// ============ 登录页状态 ============
const mode = ref<AuthMode>('login')
const message = useMessage()
const currentUser = useCurrentUser()
const permissionStore = usePermissionStore()
const route = useRoute()
const router = useRouter()
const isLoginSubmitting = ref(false)
const isRequestSubmitting = ref(false)

const loginForm = reactive<LoginForm>({
  username: '',
  password: '',
})

const requestForm = reactive<RequestForm>({
  username: '',
  email: '',
  password: '',
  passwordConfirm: '',
})

const loginErrors = reactive<Partial<Record<keyof LoginForm, string>>>({})
const requestErrors = reactive<Partial<Record<keyof RequestForm, string>>>({})

const visiblePasswords = reactive<Record<PasswordField, boolean>>({
  login: false,
  request: false,
  confirm: false,
})

const pageTitle = computed(() => (mode.value === 'login' ? '欢迎回来' : '申请加入'))

const pageSubtitle = computed(() =>
  mode.value === 'login' ? '登录 Estrella 系统' : '提交后由管理员审核',
)

// ============ 登录和申请加入切换 ============
function switchMode(nextMode: AuthMode) {
  mode.value = nextMode
}

function togglePassword(field: PasswordField) {
  visiblePasswords[field] = !visiblePasswords[field]
}

function passwordType(field: PasswordField) {
  return visiblePasswords[field] ? 'text' : 'password'
}

// ============ 清除字段错误 ============
function clearLoginError(field: keyof LoginForm) {
  delete loginErrors[field]
}

function clearRequestError(field: keyof RequestForm) {
  delete requestErrors[field]
}

// ============ 登录表单校验 ============
function validateLoginForm() {
  Object.keys(loginErrors).forEach((key) => {
    delete loginErrors[key as keyof LoginForm]
  })

  if (!loginForm.username.trim()) {
    loginErrors.username = '请输入用户名'
  }

  if (!loginForm.password) {
    loginErrors.password = '请输入密码'
  }

  return Object.keys(loginErrors).length === 0
}

// ============ 获取登录后的跳转地址 ============
function getLoginRedirect() {
  const redirect = route.query.redirect

  // 只允许跳转到当前网站内部，不能跳转外部网址。
  if (
    typeof redirect === 'string' &&
    redirect.startsWith('/') &&
    !redirect.startsWith('//')
  ) {
    return redirect
  }

  return '/admin'
}

// ============ 提交登录 ============
async function handleLogin() {
  if (!validateLoginForm() || isLoginSubmitting.value) return

  isLoginSubmitting.value = true

  try {
    const result = await login({
      username: loginForm.username.trim(),
      password: loginForm.password,
    })

    saveTokens(result.data)
    currentUser.setCurrentUser(result.data.user)
    await permissionStore.loadAccess({ force: true })
    message.success(result.message)

    await router.replace(getLoginRedirect())
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)

    if (fieldErrors.username) {
      loginErrors.username = fieldErrors.username
    }

    if (fieldErrors.password) {
      loginErrors.password = fieldErrors.password
    }

    const handledFields = ['username', 'password']
    const hasUnhandledError = Object.keys(fieldErrors).some(
      (field) => !handledFields.includes(field),
    )

    if (Object.keys(fieldErrors).length === 0 || hasUnhandledError) {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isLoginSubmitting.value = false
  }
}

// ============ 清空申请表单 ============
function resetRequestForm() {
  requestForm.username = ''
  requestForm.email = ''
  requestForm.password = ''
  requestForm.passwordConfirm = ''

  visiblePasswords.request = false
  visiblePasswords.confirm = false

  Object.keys(requestErrors).forEach((key) => {
    delete requestErrors[key as keyof RequestForm]
  })
}

// ============ 申请加入表单校验 ============
function validateRequestForm() {
  Object.keys(requestErrors).forEach((key) => {
    delete requestErrors[key as keyof RequestForm]
  })

  if (!requestForm.username.trim()) {
    requestErrors.username = '请输入用户名'
  }

  if (requestForm.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(requestForm.email)) {
    requestErrors.email = '请输入正确的邮箱地址'
  }

  if (!requestForm.password) {
    requestErrors.password = '请输入密码'
  }

  if (!requestForm.passwordConfirm) {
    requestErrors.passwordConfirm = '请再次输入密码'
  } else if (requestForm.passwordConfirm !== requestForm.password) {
    requestErrors.passwordConfirm = '两次输入的密码不一致'
  }

  return Object.keys(requestErrors).length === 0
}

// ============ 提交申请加入 ============
async function handleRequest() {
  if (
    !validateRequestForm() ||
    isRequestSubmitting.value
  ) {
    return
  }

  isRequestSubmitting.value = true

  try {
    const username = requestForm.username.trim()

    const result = await register({
      username,
      email: requestForm.email.trim() || undefined,
      password: requestForm.password,
      password_confirm: requestForm.passwordConfirm,
    })

    // 注册成功后，把用户名带回登录表单。
    loginForm.username = username
    loginForm.password = ''

    resetRequestForm()
    switchMode('login')

    message.success(result.message)
  } catch (error) {
    const fieldErrors = getApiFieldErrors(error)

    if (fieldErrors.username) {
      requestErrors.username = fieldErrors.username
    }

    if (fieldErrors.email) {
      requestErrors.email = fieldErrors.email
    }

    if (fieldErrors.password) {
      requestErrors.password = fieldErrors.password
    }

    if (fieldErrors.password_confirm) {
      requestErrors.passwordConfirm =
        fieldErrors.password_confirm
    }

    const handledFields = [
      'username',
      'email',
      'password',
      'password_confirm',
    ]
    const hasUnhandledError = Object.keys(fieldErrors).some(
      (field) => !handledFields.includes(field),
    )

    // 没有对应字段或存在未知字段时，使用顶部公共消息提示。
    if (Object.keys(fieldErrors).length === 0 || hasUnhandledError) {
      message.error(getApiErrorMessage(error))
    }
  } finally {
    isRequestSubmitting.value = false
  }
}
</script>

<template>
  <main class="auth-page">
    <div class="page-shell">
      <!-- ============ 登录页左侧 ============ -->
      <section class="visual-side" aria-label="Estrella 品牌介绍">
        <div class="brand">
          <span class="brand-mark" aria-hidden="true">
            <i class="bi bi-stars"></i>
          </span>
          Estrella
        </div>

        <div class="orbit-art" aria-hidden="true">
          <span class="orbit orbit-one"></span>
          <span class="orbit orbit-two"></span>
          <span class="orbit orbit-three"></span>
          <span class="star-core">
            <i class="bi bi-star"></i>
          </span>
          <span class="planet planet-pink"></span>
          <span class="planet planet-green"></span>
          <span class="planet planet-amber"></span>
        </div>
      </section>

      <!-- ============ 登录页表单 ============ -->
      <section class="form-side">
        <div class="mobile-brand" aria-label="Estrella">
          <span class="brand-mark" aria-hidden="true">
            <i class="bi bi-stars"></i>
          </span>
          Estrella
        </div>

        <div class="auth-card">
          <header class="auth-head">
            <h1>{{ pageTitle }}</h1>
            <p>{{ pageSubtitle }}</p>
          </header>

          <div class="auth-switch" role="tablist" aria-label="账号入口" :data-mode="mode">
            <button class="switch-button" type="button" role="tab" :aria-selected="mode === 'login'"
              @click="switchMode('login')">
              登录
            </button>
            <button class="switch-button" type="button" role="tab" :aria-selected="mode === 'request'"
              @click="switchMode('request')">
              申请加入
            </button>
          </div>

          <div class="panel-stack">
            <!-- ============ 登录表单 ============ -->
            <form class="auth-panel" :class="{ 'is-active': mode === 'login' }" :aria-hidden="mode !== 'login'"
              :inert="mode !== 'login'" novalidate @submit.prevent="handleLogin">
              <div class="field">
                <div class="field-top">
                  <label for="login-username">用户名</label>
                </div>
                <div class="input-wrap">
                  <i class="bi bi-person input-icon" aria-hidden="true"></i>
                  <input id="login-username" v-model="loginForm.username" name="username" autocomplete="username"
                    placeholder="请输入用户名" :aria-invalid="Boolean(loginErrors.username)"
                    @input="clearLoginError('username')" />
                </div>
                <p v-if="loginErrors.username" class="field-error">{{ loginErrors.username }}</p>
              </div>

              <div class="field">
                <div class="field-top">
                  <label for="login-password">密码</label>
                </div>
                <div class="input-wrap">
                  <i class="bi bi-lock input-icon" aria-hidden="true"></i>
                  <input id="login-password" v-model="loginForm.password" name="password" :type="passwordType('login')"
                    autocomplete="current-password" placeholder="请输入密码" :aria-invalid="Boolean(loginErrors.password)"
                    @input="clearLoginError('password')" />
                  <button class="eye-button" type="button" :aria-label="visiblePasswords.login ? '隐藏密码' : '显示密码'"
                    :aria-pressed="visiblePasswords.login" @click="togglePassword('login')">
                    <i class="bi" :class="visiblePasswords.login ? 'bi-eye-slash' : 'bi-eye'" aria-hidden="true"></i>
                  </button>
                </div>
                <p v-if="loginErrors.password" class="field-error">{{ loginErrors.password }}</p>
              </div>

              <button class="primary-button" type="submit" :disabled="isLoginSubmitting">
                <template v-if="isLoginSubmitting">
                  <i class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
                  正在登录
                </template>

                <template v-else>
                  进入仪表盘 <span aria-hidden="true">→</span>
                </template>
              </button>
            </form>

            <!-- ============ 申请加入表单 ============ -->
            <form class="auth-panel" :class="{ 'is-active': mode === 'request' }" :aria-hidden="mode !== 'request'"
              :inert="mode !== 'request'" novalidate @submit.prevent="handleRequest">
              <div class="field">
                <div class="field-top">
                  <label for="request-username">用户名</label>
                </div>
                <div class="input-wrap">
                  <i class="bi bi-person input-icon" aria-hidden="true"></i>
                  <input id="request-username" v-model="requestForm.username" name="username" autocomplete="username"
                    placeholder="请输入用户名" :aria-invalid="Boolean(requestErrors.username)"
                    @input="clearRequestError('username')" />
                </div>
                <p v-if="requestErrors.username" class="field-error">
                  {{ requestErrors.username }}
                </p>
              </div>

              <div class="field">
                <div class="field-top">
                  <label for="request-email">邮箱 <span class="optional">选填</span></label>
                </div>
                <div class="input-wrap">
                  <i class="bi bi-envelope input-icon" aria-hidden="true"></i>
                  <input id="request-email" v-model="requestForm.email" name="email" type="email" autocomplete="email"
                    placeholder="请输入邮箱（选填）" :aria-invalid="Boolean(requestErrors.email)"
                    @input="clearRequestError('email')" />
                </div>
                <p v-if="requestErrors.email" class="field-error">{{ requestErrors.email }}</p>
              </div>

              <div class="field">
                <div class="field-top">
                  <label for="request-password">密码</label>
                </div>
                <div class="input-wrap">
                  <i class="bi bi-lock input-icon" aria-hidden="true"></i>
                  <input id="request-password" v-model="requestForm.password" name="password"
                    :type="passwordType('request')" autocomplete="new-password" placeholder="请设置密码"
                    :aria-invalid="Boolean(requestErrors.password)" @input="clearRequestError('password')" />
                  <button class="eye-button" type="button" :aria-label="visiblePasswords.request ? '隐藏密码' : '显示密码'"
                    :aria-pressed="visiblePasswords.request" @click="togglePassword('request')">
                    <i class="bi" :class="visiblePasswords.request ? 'bi-eye-slash' : 'bi-eye'" aria-hidden="true"></i>
                  </button>
                </div>
                <p v-if="requestErrors.password" class="field-error">
                  {{ requestErrors.password }}
                </p>
              </div>

              <div class="field">
                <div class="field-top">
                  <label for="request-password-confirm">确认密码</label>
                </div>
                <div class="input-wrap">
                  <i class="bi bi-lock input-icon" aria-hidden="true"></i>
                  <input id="request-password-confirm" v-model="requestForm.passwordConfirm" name="password_confirm"
                    :type="passwordType('confirm')" autocomplete="new-password" placeholder="请再次输入密码"
                    :aria-invalid="Boolean(requestErrors.passwordConfirm)"
                    @input="clearRequestError('passwordConfirm')" />
                  <button class="eye-button" type="button" :aria-label="visiblePasswords.confirm ? '隐藏密码' : '显示密码'"
                    :aria-pressed="visiblePasswords.confirm" @click="togglePassword('confirm')">
                    <i class="bi" :class="visiblePasswords.confirm ? 'bi-eye-slash' : 'bi-eye'" aria-hidden="true"></i>
                  </button>
                </div>
                <p v-if="requestErrors.passwordConfirm" class="field-error">
                  {{ requestErrors.passwordConfirm }}
                </p>
              </div>

              <button class="primary-button" type="submit" :disabled="isRequestSubmitting">
                <template v-if="isRequestSubmitting">
                  <i class="bi bi-arrow-repeat loading-icon" aria-hidden="true"></i>
                  正在提交
                </template>

                <template v-else>
                  提交申请 <span aria-hidden="true">→</span>
                </template>
              </button>
            </form>
          </div>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
/* ============ 页面整体样式 ============ */
.auth-page {
  display: grid;
  min-width: 320px;
  min-height: 100vh;
  min-height: 100dvh;
  place-items: center;
  overflow: auto;
  padding: 12px 0;
  color: var(--color-text);
  background: var(--color-page-background);
  font-family: var(--font-family-base);
  font-size: 15px;
  font-synthesis: none;
  letter-spacing: 0.012em;
  line-height: 1.68;
  text-rendering: optimizeLegibility;
}

.page-shell {
  display: grid;
  grid-template-columns: minmax(420px, 1.08fr) minmax(440px, 0.92fr);
  width: min(1180px, calc(100% - 32px));
  height: min(760px, calc(100dvh - 24px));
  min-height: 740px;
  margin: 0;
  overflow: hidden;
  border-radius: 30px;
  background: var(--color-surface);
  box-shadow:
    0 24px 70px rgb(99 102 241 / 13%),
    0 8px 24px rgb(71 85 105 / 7%);
}

/* ============ 登录页左侧样式 ============ */
.visual-side {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-height: 100%;
  padding: 40px 44px;
  overflow: hidden;
  background: rgb(255 255 255 / 74%);
}

.brand,
.mobile-brand {
  position: relative;
  z-index: 3;
  display: flex;
  align-items: center;
  gap: 12px;
  color: var(--color-heading);
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 0.025em;
}

.brand-mark {
  display: grid;
  width: 44px;
  height: 44px;
  border-radius: 16px;
  color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: 0 10px 24px rgb(99 102 241 / 18%);
  place-items: center;
}

.brand-mark i {
  display: grid;
  font-size: 23px;
  line-height: 1;
  place-items: center;
}

.mobile-brand {
  display: none;
}

.orbit-art {
  position: absolute;
  top: 50%;
  left: 56%;
  width: min(38vw, 520px);
  aspect-ratio: 1;
  pointer-events: none;
  transform: translate(-50%, -53%);
}

.orbit {
  position: absolute;
  inset: 50%;
  border-radius: 9999px;
  box-shadow:
    0 0 0 1px rgb(99 102 241 / 13%),
    0 22px 60px rgb(99 102 241 / 7%);
  transform: translate(-50%, -50%);
}

.orbit-one {
  width: 88%;
  height: 88%;
}

.orbit-two {
  width: 63%;
  height: 63%;
}

.orbit-three {
  width: 37%;
  height: 37%;
  background: rgb(99 102 241 / 7%);
  box-shadow: 0 20px 60px rgb(99 102 241 / 12%);
}

.star-core {
  position: absolute;
  top: 50%;
  left: 50%;
  display: grid;
  width: 78px;
  height: 78px;
  border-radius: 26px;
  color: var(--color-primary);
  background: var(--color-surface);
  box-shadow: 0 20px 48px rgb(99 102 241 / 24%);
  place-items: center;
  transform: translate(-50%, -50%) rotate(8deg);
}

.star-core i {
  display: grid;
  font-size: 36px;
  line-height: 1;
  place-items: center;
  transform: rotate(-8deg);
}

.planet {
  position: absolute;
  border-radius: 9999px;
  box-shadow: 0 12px 28px rgb(99 102 241 / 16%);
}

.planet-pink {
  top: 15%;
  right: 17%;
  width: 18px;
  height: 18px;
  background: var(--color-accent-pink);
}

.planet-green {
  bottom: 26%;
  left: 13%;
  width: 14px;
  height: 14px;
  background: var(--color-accent-green);
}

.planet-amber {
  right: 23%;
  bottom: 12%;
  width: 12px;
  height: 12px;
  background: var(--color-accent-amber);
}

/* ============ 表单区域样式 ============ */
.form-side {
  position: relative;
  display: grid;
  min-height: 100%;
  padding: 18px;
  background: var(--color-surface);
  place-items: center;
}

.form-side::before {
  position: absolute;
  top: 25%;
  left: 0;
  width: 1px;
  height: 50%;
  background: var(--color-border);
  content: '';
}

.auth-card {
  width: min(410px, 100%);
  min-height: 0;
  padding: 20px;
}

.auth-head {
  margin-bottom: 28px;
}

.auth-head h1 {
  margin: 0;
  color: var(--color-heading);
  font-size: 31px;
  letter-spacing: 0;
  line-height: 1.3;
}

.auth-head p {
  margin: 8px 0 0;
  color: var(--color-text-muted);
  font-size: 14px;
}

.auth-switch {
  position: relative;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  margin-bottom: 24px;
  padding: 5px;
  border-radius: 20px;
  background: var(--color-page-background);
}

.auth-switch::before {
  position: absolute;
  top: 5px;
  bottom: 5px;
  left: 5px;
  z-index: 0;
  width: calc(50% - 8px);
  border-radius: 16px;
  background: var(--color-surface);
  box-shadow: 0 7px 18px rgb(99 102 241 / 13%);
  content: '';
  transform: translateX(0);
  transition: transform 300ms ease-in-out;
}

.auth-switch[data-mode='request']::before {
  transform: translateX(calc(100% + 6px));
}

.switch-button {
  position: relative;
  z-index: 1;
  min-height: 44px;
  border: 0;
  border-radius: 16px;
  color: #646d7e;
  background: transparent;
  cursor: pointer;
  font-weight: 600;
  transition:
    color 200ms ease-in-out,
    transform 200ms ease-in-out;
}

.switch-button[aria-selected='true'],
.switch-button:hover {
  color: var(--color-primary);
}

.switch-button:hover {
  transform: translateY(-1px);
}

.switch-button:active {
  transform: scale(0.97);
}

.panel-stack {
  position: relative;
  min-height: 500px;
}

.auth-panel {
  position: absolute;
  inset: 0;
  opacity: 0;
  visibility: hidden;
  pointer-events: none;
  transform: translateX(14px);
  transition:
    opacity 320ms ease-in-out,
    transform 320ms ease-in-out,
    visibility 0s linear 320ms;
}

.auth-panel.is-active {
  opacity: 1;
  visibility: visible;
  pointer-events: auto;
  transform: translateX(0);
  transition-delay: 0s;
}

.field {
  margin-bottom: 10px;
}

.field-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 7px;
}

label {
  color: #374151;
  font-size: 13px;
  font-weight: 600;
}

.optional {
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 400;
}

.input-wrap {
  position: relative;
}

.input-icon {
  position: absolute;
  top: 50%;
  left: 16px;
  display: grid;
  width: 20px;
  height: 20px;
  color: #7c8494;
  font-size: 18px;
  line-height: 1;
  pointer-events: none;
  place-items: center;
  transform: translateY(-50%);
}

input {
  width: 100%;
  min-height: 48px;
  padding: 10px 48px;
  border: 0;
  border-radius: 17px;
  outline: none;
  color: var(--color-heading);
  background: var(--color-input-background);
  transition:
    background 200ms ease-in-out,
    box-shadow 200ms ease-in-out;
}

input::placeholder {
  color: #8c94a3;
}

input:focus {
  background: var(--color-surface);
  box-shadow:
    0 0 0 4px rgb(99 102 241 / 14%),
    0 10px 24px rgb(99 102 241 / 10%);
}

/* ============ 登录按钮状态 ============ */
.primary-button:disabled {
  cursor: wait;
  opacity: 0.75;
  transform: none;
}

.loading-icon {
  font-size: 17px;
  line-height: 1;
  animation: loading-rotate 800ms linear infinite;
}

@keyframes loading-rotate {
  to {
    transform: rotate(360deg);
  }
}

/* ============ 字段错误样式 ============ */
input[aria-invalid='true'] {
  background: var(--color-message-error-background);
  box-shadow: 0 0 0 2px rgb(196 71 91 / 18%);
}

.input-wrap:has(input[aria-invalid='true']) .input-icon {
  color: var(--color-message-error);
}

.field-error {
  margin: 6px 4px 0;
  color: var(--color-message-error);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
}

.input-wrap:focus-within .input-icon {
  color: var(--color-primary);
}

.eye-button {
  position: absolute;
  top: 50%;
  right: 7px;
  display: grid;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 14px;
  color: var(--color-text-muted);
  background: transparent;
  cursor: pointer;
  place-items: center;
  transform: translateY(-50%);
  transition:
    color 200ms ease-in-out,
    background 200ms ease-in-out,
    box-shadow 200ms ease-in-out;
}

.eye-button:hover {
  color: var(--color-primary);
  background: rgb(99 102 241 / 9%);
  box-shadow: 0 8px 20px rgb(99 102 241 / 12%);
}

.eye-button i {
  display: grid;
  font-size: 19px;
  line-height: 1;
  place-items: center;
}

.primary-button {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 51px;
  gap: 10px;
  margin-top: 16px;
  border: 0;
  border-radius: 17px;
  color: var(--color-surface);
  background: var(--color-primary);
  box-shadow: 0 12px 26px rgb(99 102 241 / 28%);
  cursor: pointer;
  font-weight: 600;
  transition:
    transform 200ms ease-in-out,
    box-shadow 200ms ease-in-out;
}

.primary-button:hover {
  box-shadow: 0 16px 30px rgb(99 102 241 / 36%);
  transform: translateY(-2px);
}

.primary-button:active {
  box-shadow:
    inset 0 4px 8px rgb(68 70 170 / 22%),
    0 7px 16px rgb(99 102 241 / 20%);
  transform: scale(0.98);
}

button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 5px rgb(99 102 241 / 18%);
}

/* ============ 平板和手机样式 ============ */
@media (max-width: 900px) {
  .auth-page {
    display: block;
    padding: 0;
  }

  .page-shell {
    grid-template-columns: 1fr;
    width: 100%;
    height: auto;
    min-height: 100vh;
    min-height: 100svh;
    margin: 0;
    border-radius: 0;
    background: var(--color-page-background);
    box-shadow: none;
  }

  .visual-side {
    display: none;
  }

  .form-side {
    display: block;
    min-height: 100vh;
    min-height: 100svh;
    padding: 22px 24px 28px;
    background: var(--color-page-background);
  }

  .form-side::before {
    display: none;
  }

  .mobile-brand {
    display: flex;
    width: min(410px, 100%);
    gap: 10px;
    margin: 0 auto 12px;
    font-size: 18px;
  }

  .mobile-brand .brand-mark {
    width: 40px;
    height: 40px;
    border-radius: 14px;
  }

  .auth-card {
    margin: 0 auto;
    border: 0;
    border-radius: 0;
    background: transparent;
    box-shadow: none;
  }

  .panel-stack {
    min-height: 0;
  }

  .auth-panel.is-active {
    position: relative;
  }
}

@media (max-width: 560px) {
  .form-side {
    padding: 18px 20px 28px;
  }

  .auth-card {
    width: 100%;
    min-height: 0;
    padding: 18px 0 24px;
  }

  .auth-head {
    margin-bottom: 24px;
  }

  .auth-head h1 {
    font-size: 29px;
  }
}

@media (prefers-reduced-motion: reduce) {

  *,
  *::before,
  *::after {
    transition-duration: 0.01ms !important;
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
  }
}

/* ============ 本阶段统一登录和申请加入视觉规范 ============ */
.auth-page {
  padding: var(--space-3) 0;
  font-size: var(--font-size-body);
  letter-spacing: normal;
  line-height: 1.6;
}

.page-shell {
  width: min(1180px, calc(100% - var(--space-8)));
  height: min(760px, calc(100dvh - var(--space-6)));
  border-radius: var(--radius-panel);
  box-shadow: var(--shadow-modal);
}

.visual-side {
  padding: var(--space-10);
}

.brand,
.mobile-brand {
  gap: var(--space-3);
  font-size: var(--font-size-section-title);
  font-weight: 600;
}

.brand-mark {
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-card);
}

.brand-mark i {
  font-size: var(--font-size-page-title);
}

.form-side {
  padding: var(--space-5);
}

.auth-card {
  padding: var(--space-5);
}

.auth-head {
  margin-bottom: var(--space-6);
}

.auth-head h1 {
  font-size: var(--font-size-page-title);
  font-weight: 600;
}

.auth-head p {
  margin-top: var(--space-2);
  font-size: var(--font-size-body);
}

.auth-switch {
  gap: var(--space-1);
  margin-bottom: var(--space-6);
  padding: var(--space-1);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-control);
  background: var(--color-divider);
}

.auth-switch::before {
  top: var(--space-1);
  bottom: var(--space-1);
  left: var(--space-1);
  border-radius: var(--radius-small);
  background: var(--color-surface);
  box-shadow: var(--shadow-navigation-active);
}

.switch-button {
  min-height: var(--control-height-large);
  border-radius: var(--radius-small);
  font-size: var(--font-size-body);
  transition: color 180ms ease-in-out, background-color 180ms ease-in-out;
}

.switch-button:hover,
.switch-button:active {
  transform: none;
}

.field {
  margin-bottom: var(--space-3);
}

.field-top {
  margin-bottom: var(--space-2);
}

label {
  font-size: var(--font-size-secondary);
}

.optional {
  font-size: var(--font-size-caption);
}

.input-icon {
  left: var(--space-4);
  font-size: var(--font-size-section-title);
}

input {
  min-height: var(--control-height-large);
  padding: 0 48px;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  font-size: var(--font-size-body);
}

input:focus {
  border-color: var(--color-hover-border);
  box-shadow: var(--shadow-focus);
}

.field-error {
  margin-top: var(--space-1);
  font-size: var(--font-size-caption);
}

.eye-button {
  width: var(--control-height-default);
  height: var(--control-height-default);
  border-radius: var(--radius-small);
}

.eye-button:hover {
  box-shadow: none;
}

.eye-button i,
.loading-icon {
  font-size: var(--font-size-card-title);
}

.primary-button {
  min-height: var(--control-height-large);
  gap: var(--space-2);
  margin-top: var(--space-4);
  border-radius: var(--radius-control);
  box-shadow: var(--shadow-card-hover);
  font-size: var(--font-size-body);
  transition: background-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.primary-button:hover {
  background: var(--color-primary-hover);
  box-shadow: var(--shadow-card-hover);
  transform: none;
}

.primary-button:active {
  box-shadow: var(--shadow-card);
  transform: none;
}

button:focus-visible {
  box-shadow: var(--shadow-focus);
}

@media (max-width: 900px) {
  .form-side {
    padding: var(--space-5) var(--space-6) var(--space-8);
  }

  .mobile-brand {
    margin-bottom: var(--space-3);
    font-size: var(--font-size-card-title);
  }

  .mobile-brand .brand-mark {
    border-radius: var(--radius-control);
  }
}

@media (max-width: 560px) {
  .form-side {
    padding: var(--space-4) var(--space-4) var(--space-6);
  }

  .auth-card {
    padding: var(--space-4) 0 var(--space-6);
  }

  .auth-head {
    margin-bottom: var(--space-5);
  }

  .auth-head h1 {
    font-size: var(--font-size-page-title);
  }
}

/* ============ 手机端直接使用页面布局，不显示外层卡片 ============ */
@media (max-width: 900px) {
  .auth-page {
    padding: 0;
    background: var(--color-page-background);
  }

  .page-shell {
    width: 100%;
    min-height: 100dvh;
    border: 0;
    border-radius: 0;
    background: var(--color-page-background);
    box-shadow: none;
  }

  .form-side,
  .auth-card {
    border: 0;
    border-radius: 0;
    background: transparent;
    box-shadow: none;
  }
}
</style>
