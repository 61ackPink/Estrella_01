<script setup lang="ts">
// 当前用户修改资料、头像和密码的页面

import {
    computed,
    onUnmounted,
    reactive,
    ref,
    watch,
} from 'vue'
import { useRouter } from 'vue-router'

import {
    getApiErrorMessage,
    getApiFieldErrors,
} from '@/api/error'
import AppFormField from '@/components/forms/AppFormField.vue'
import { useCurrentUser } from '@/composables/useCurrentUser'
import { useMessage } from '@/composables/useMessage'
import { clearTokens } from '@/modules/auth/token'
import { usePermissionStore } from '@/stores/permission'
import {
    changePassword,
    updateCurrentUser,
} from '@/modules/user/api'

type ProfileTab = 'profile' | 'security'

interface ProfileForm {
    nickname: string
    email: string
}

interface PasswordForm {
    oldPassword: string
    newPassword: string
    confirmPassword: string
}

// ============ 页面状态 ============
const activeTab = ref<ProfileTab>('profile')
const isProfileSaving = ref(false)
const isPasswordSaving = ref(false)

const passwordVisibility = reactive({
    oldPassword: false,
    newPassword: false,
    confirmPassword: false,
})

const avatarInput = ref<HTMLInputElement | null>(null)
const selectedAvatar = ref<File | null>(null)
const avatarPreviewUrl = ref('')
const failedAvatarUrl = ref('')

const router = useRouter()
const message = useMessage()
const permissionStore = usePermissionStore()

const {
    currentUser,
    setCurrentUser,
    clearCurrentUser,
} = useCurrentUser()

// ============ 个人资料表单 ============
const profileForm = reactive<ProfileForm>({
    nickname: '',
    email: '',
})

const profileErrors = reactive<
    Partial<Record<keyof ProfileForm | 'avatar', string>>
>({})

// ============ 修改密码表单 ============
const passwordForm = reactive<PasswordForm>({
    oldPassword: '',
    newPassword: '',
    confirmPassword: '',
})

const passwordErrors = reactive<
    Partial<Record<keyof PasswordForm, string>>
>({})

// ============ 用户显示信息 ============
const displayName = computed(() => {
    return (
        currentUser.value?.nickname ||
        currentUser.value?.username ||
        'Estrella 用户'
    )
})

const avatarText = computed(() => {
    return displayName.value
        .trim()
        .slice(0, 2)
        .toUpperCase()
})

const avatarUrl = computed(() => {
    const avatar = (
        avatarPreviewUrl.value ||
        currentUser.value?.avatar ||
        ''
    )

    return avatar === failedAvatarUrl.value ? '' : avatar
})

const hasProfileChanges = computed(() => {
    const nickname = currentUser.value?.nickname || ''
    const email = currentUser.value?.email || ''

    return (
        profileForm.nickname.trim() !== nickname ||
        profileForm.email.trim() !== email ||
        Boolean(selectedAvatar.value)
    )
})

// 当前用户恢复后，把资料填进表单。
watch(
    currentUser,
    (user) => {
        if (!user) return

        profileForm.nickname = user.nickname || ''
        profileForm.email = user.email || ''
    },
    {
        immediate: true,
    },
)

// ============ 切换标签 ============
function switchTab(tab: ProfileTab) {
    activeTab.value = tab
}

// ============ 清除字段错误 ============
function clearProfileError(
    field: keyof ProfileForm | 'avatar',
) {
    delete profileErrors[field]
}

function clearPasswordError(
    field: keyof PasswordForm,
) {
    delete passwordErrors[field]
}

// ============ 查看或隐藏密码 ============
function togglePasswordVisibility(
    field: keyof typeof passwordVisibility,
) {
    passwordVisibility[field] = !passwordVisibility[field]
}

// ============ 选择头像 ============
function openAvatarPicker() {
    avatarInput.value?.click()
}

function revokeAvatarPreview() {
    if (!avatarPreviewUrl.value) return

    URL.revokeObjectURL(avatarPreviewUrl.value)
    avatarPreviewUrl.value = ''
}

function handleAvatarChange(event: Event) {
    const input = event.target as HTMLInputElement
    const file = input.files?.[0]

    delete profileErrors.avatar

    if (!file) return

    const allowedTypes = [
        'image/jpeg',
        'image/png',
        'image/webp',
    ]

    if (!allowedTypes.includes(file.type)) {
        profileErrors.avatar =
            '头像只支持 JPG、PNG 和 WebP'
        input.value = ''
        return
    }

    if (file.size > 2 * 1024 * 1024) {
        profileErrors.avatar = '头像不能超过 2MB'
        input.value = ''
        return
    }

    revokeAvatarPreview()

    selectedAvatar.value = file
    avatarPreviewUrl.value = URL.createObjectURL(file)
}

function handleAvatarError() {
    failedAvatarUrl.value = avatarUrl.value

    if (selectedAvatar.value) {
        profileErrors.avatar = '无法预览这张图片，请重新选择'
    }
}

// ============ 个人资料校验 ============
function validateProfileForm() {
    Object.keys(profileErrors).forEach((key) => {
        delete profileErrors[
            key as keyof typeof profileErrors
        ]
    })

    if (
        profileForm.email.trim() &&
        !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(
            profileForm.email,
        )
    ) {
        profileErrors.email = '请输入正确的邮箱地址'
    }

    return Object.keys(profileErrors).length === 0
}

// ============ 保存个人资料 ============
async function handleProfileSave() {
    if (
        !validateProfileForm() ||
        isProfileSaving.value
    ) {
        return
    }

    if (!hasProfileChanges.value) {
        message.info('个人资料没有变更')
        return
    }

    isProfileSaving.value = true

    try {
        const result = await updateCurrentUser({
            nickname: profileForm.nickname.trim(),
            email: profileForm.email.trim(),
            avatar: selectedAvatar.value || undefined,
        })

        setCurrentUser(result.data)

        selectedAvatar.value = null
        revokeAvatarPreview()

        if (avatarInput.value) {
            avatarInput.value.value = ''
        }

        message.success(result.message)
    } catch (error) {
        const fieldErrors = getApiFieldErrors(error)

        if (fieldErrors.nickname) {
            profileErrors.nickname = fieldErrors.nickname
        }

        if (fieldErrors.email) {
            profileErrors.email = fieldErrors.email
        }

        if (fieldErrors.avatar) {
            profileErrors.avatar = fieldErrors.avatar
        }

        const handledFields = ['nickname', 'email', 'avatar']
        const hasUnhandledError = Object.keys(fieldErrors).some(
            (field) => !handledFields.includes(field),
        )

        if (Object.keys(fieldErrors).length === 0 || hasUnhandledError) {
            message.error(getApiErrorMessage(error))
        }
    } finally {
        isProfileSaving.value = false
    }
}

// ============ 修改密码校验 ============
function validatePasswordForm() {
    Object.keys(passwordErrors).forEach((key) => {
        delete passwordErrors[key as keyof PasswordForm]
    })

    if (!passwordForm.oldPassword) {
        passwordErrors.oldPassword = '请输入当前密码'
    }

    if (!passwordForm.newPassword) {
        passwordErrors.newPassword = '请输入新密码'
    }

    if (!passwordForm.confirmPassword) {
        passwordErrors.confirmPassword =
            '请再次输入新密码'
    } else if (
        passwordForm.confirmPassword !==
        passwordForm.newPassword
    ) {
        passwordErrors.confirmPassword =
            '两次输入的新密码不一致'
    }

    return Object.keys(passwordErrors).length === 0
}

// ============ 提交修改密码 ============
async function handlePasswordSave() {
    if (
        !validatePasswordForm() ||
        isPasswordSaving.value
    ) {
        return
    }

    isPasswordSaving.value = true

    try {
        const result = await changePassword({
            old_password: passwordForm.oldPassword,
            new_password: passwordForm.newPassword,
            confirm_password:
                passwordForm.confirmPassword,
        })

        clearTokens()
        clearCurrentUser()
        permissionStore.clearAccess()

        message.success(result.message)

        await router.replace({
            name: 'login',
        })
    } catch (error) {
        const fieldErrors = getApiFieldErrors(error)

        if (fieldErrors.old_password) {
            passwordErrors.oldPassword =
                fieldErrors.old_password
        }

        if (fieldErrors.new_password) {
            passwordErrors.newPassword =
                fieldErrors.new_password
        }

        if (fieldErrors.confirm_password) {
            passwordErrors.confirmPassword =
                fieldErrors.confirm_password
        }

        const handledFields = [
            'old_password',
            'new_password',
            'confirm_password',
        ]
        const hasUnhandledError = Object.keys(fieldErrors).some(
            (field) => !handledFields.includes(field),
        )

        if (Object.keys(fieldErrors).length === 0 || hasUnhandledError) {
            message.error(getApiErrorMessage(error))
        }
    } finally {
        isPasswordSaving.value = false
    }
}

onUnmounted(() => {
    revokeAvatarPreview()
})
</script>

<template>
    <div class="profile-page">
        <div class="settings-shell">
            <!-- ============ 左侧账号信息 ============ -->
            <aside class="profile-summary">
                <div class="account-card">
                    <button class="avatar-area" type="button" aria-label="更换头像" @click="openAvatarPicker">
                        <img v-if="avatarUrl" class="profile-avatar" :src="avatarUrl" alt="当前用户头像"
                            @error="handleAvatarError" />

                        <span v-else class="profile-avatar avatar-placeholder">
                            {{ avatarText }}
                        </span>

                        <span class="avatar-button" aria-hidden="true">
                            <i class="bi bi-camera" aria-hidden="true"></i>
                        </span>

                    </button>

                    <input ref="avatarInput" class="avatar-input" type="file" accept="image/jpeg,image/png,image/webp"
                        @change="handleAvatarChange" />

                    <h1 class="summary-name">{{ displayName }}</h1>

                    <p class="summary-email">
                        {{ currentUser?.email || '暂未填写邮箱' }}
                    </p>

                    <p class="avatar-help">
                        点击头像更换图片，支持 JPG、PNG、WebP，最大 2MB
                    </p>

                    <p v-if="profileErrors.avatar" class="field-error avatar-error">
                        {{ profileErrors.avatar }}
                    </p>
                </div>

                <!-- ============ 设置导航 ============ -->
                <div class="profile-tabs" role="tablist" aria-label="账号设置">
                    <button type="button" role="tab" :aria-selected="activeTab === 'profile'"
                        :class="{ 'is-active': activeTab === 'profile' }" @click="switchTab('profile')">
                        <i class="bi bi-person" aria-hidden="true"></i>
                        <span>个人资料</span>
                        <i class="bi bi-chevron-right tab-arrow" aria-hidden="true"></i>
                    </button>

                    <button type="button" role="tab" :aria-selected="activeTab === 'security'"
                        :class="{ 'is-active': activeTab === 'security' }" @click="switchTab('security')">
                        <i class="bi bi-shield-lock" aria-hidden="true"></i>
                        <span>安全设置</span>
                        <i class="bi bi-chevron-right tab-arrow" aria-hidden="true"></i>
                    </button>
                </div>
            </aside>

            <!-- ============ 右侧设置内容 ============ -->
            <section class="profile-panel">
                <Transition name="app-fade-slide" mode="out-in">
                    <!-- ============ 个人资料表单 ============ -->
                    <form v-if="activeTab === 'profile'" key="profile" class="settings-form" novalidate
                        @submit.prevent="handleProfileSave">
                        <header class="form-heading">
                            <span class="heading-icon" aria-hidden="true">
                                <i class="bi bi-person"></i>
                            </span>
                            <div>
                                <h2>个人资料</h2>
                                <p>更新你在系统中显示的信息。</p>
                            </div>
                        </header>

                        <div class="field">
                            <label for="profile-username">用户名</label>

                            <input id="profile-username" :value="currentUser?.username" type="text" disabled />

                            <p class="field-help">
                                用户名是登录凭据，只能由管理员修改。
                            </p>
                        </div>

                        <AppFormField
                            v-slot="{ invalid, describedBy }"
                            class="field"
                            control-id="profile-nickname"
                            label="昵称"
                            :error="profileErrors.nickname"
                        >
                            <input id="profile-nickname" v-model="profileForm.nickname" class="app-field-control"
                                type="text" maxlength="100" :class="{ 'is-error': invalid }"
                                :aria-invalid="invalid" :aria-describedby="describedBy"
                                @input="clearProfileError('nickname')" />
                        </AppFormField>

                        <AppFormField
                            v-slot="{ invalid, describedBy }"
                            class="field"
                            control-id="profile-email"
                            label="邮箱"
                            :error="profileErrors.email"
                        >
                            <input id="profile-email" v-model="profileForm.email" class="app-field-control"
                                type="email" :class="{ 'is-error': invalid }" :aria-invalid="invalid"
                                :aria-describedby="describedBy" @input="clearProfileError('email')" />
                        </AppFormField>

                        <div class="form-actions">
                            <button class="save-button" type="submit" :disabled="isProfileSaving">
                                <i v-if="isProfileSaving" class="bi bi-arrow-repeat loading-icon"
                                    aria-hidden="true"></i>

                                {{
                                    isProfileSaving
                                        ? '正在保存'
                                        : '保存个人资料'
                                }}
                            </button>
                        </div>
                    </form>

                    <!-- ============ 安全设置表单 ============ -->
                    <form v-else key="security" class="settings-form" novalidate @submit.prevent="handlePasswordSave">
                        <header class="form-heading">
                            <span class="heading-icon" aria-hidden="true">
                                <i class="bi bi-shield-lock"></i>
                            </span>
                            <div>
                                <h2>安全设置</h2>
                                <p>定期更换密码可以让账号更加安全。</p>
                            </div>
                        </header>

                        <AppFormField
                            v-slot="{ invalid, describedBy }"
                            class="field"
                            control-id="old-password"
                            label="当前密码"
                            :error="passwordErrors.oldPassword"
                        >
                            <div class="password-input">
                                <input id="old-password" v-model="passwordForm.oldPassword" class="app-field-control"
                                    :type="passwordVisibility.oldPassword ? 'text' : 'password'"
                                    autocomplete="current-password" placeholder="请输入当前密码"
                                    :class="{ 'is-error': invalid }" :aria-invalid="invalid"
                                    :aria-describedby="describedBy"
                                    @input="clearPasswordError('oldPassword')" />

                                <button type="button" :aria-label="passwordVisibility.oldPassword ? '隐藏当前密码' : '显示当前密码'"
                                    @click="togglePasswordVisibility('oldPassword')">
                                    <i class="bi" :class="passwordVisibility.oldPassword ? 'bi-eye-slash' : 'bi-eye'"
                                        aria-hidden="true"></i>
                                </button>
                            </div>
                        </AppFormField>

                        <AppFormField
                            v-slot="{ invalid, describedBy }"
                            class="field"
                            control-id="new-password"
                            label="新密码"
                            :error="passwordErrors.newPassword"
                        >
                            <div class="password-input">
                                <input id="new-password" v-model="passwordForm.newPassword" class="app-field-control"
                                    :type="passwordVisibility.newPassword ? 'text' : 'password'"
                                    autocomplete="new-password" placeholder="请输入新密码"
                                    :class="{ 'is-error': invalid }" :aria-invalid="invalid"
                                    :aria-describedby="describedBy"
                                    @input="clearPasswordError('newPassword')" />

                                <button type="button" :aria-label="passwordVisibility.newPassword ? '隐藏新密码' : '显示新密码'"
                                    @click="togglePasswordVisibility('newPassword')">
                                    <i class="bi" :class="passwordVisibility.newPassword ? 'bi-eye-slash' : 'bi-eye'"
                                        aria-hidden="true"></i>
                                </button>
                            </div>
                        </AppFormField>

                        <AppFormField
                            v-slot="{ invalid, describedBy }"
                            class="field"
                            control-id="confirm-password"
                            label="确认新密码"
                            :error="passwordErrors.confirmPassword"
                        >
                            <div class="password-input">
                                <input id="confirm-password" v-model="passwordForm.confirmPassword"
                                    class="app-field-control"
                                    :type="passwordVisibility.confirmPassword ? 'text' : 'password'"
                                    autocomplete="new-password" placeholder="请再次输入新密码"
                                    :class="{ 'is-error': invalid }" :aria-invalid="invalid"
                                    :aria-describedby="describedBy"
                                    @input="clearPasswordError('confirmPassword')" />

                                <button type="button"
                                    :aria-label="passwordVisibility.confirmPassword ? '隐藏确认密码' : '显示确认密码'"
                                    @click="togglePasswordVisibility('confirmPassword')">
                                    <i class="bi"
                                        :class="passwordVisibility.confirmPassword ? 'bi-eye-slash' : 'bi-eye'"
                                        aria-hidden="true"></i>
                                </button>
                            </div>
                        </AppFormField>

                        <div class="security-tip">
                            <i class="bi bi-info-circle" aria-hidden="true"></i>
                            <span>修改成功后，当前登录会退出，需要使用新密码重新登录。</span>
                        </div>

                        <div class="form-actions">
                            <button class="save-button" type="submit" :disabled="isPasswordSaving">
                                <i v-if="isPasswordSaving" class="bi bi-arrow-repeat loading-icon"
                                    aria-hidden="true"></i>

                                {{
                                    isPasswordSaving
                                        ? '正在修改'
                                        : '修改密码'
                                }}
                            </button>
                        </div>
                    </form>
                </Transition>
            </section>
        </div>
    </div>
</template>

<style scoped>
/* ============ 页面整体布局 ============ */
.profile-page {
    width: min(1280px, 100%);
    margin: 0 auto;
}

.page-heading {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    margin-bottom: 20px;
    padding: 8px 2px 0;
}

.page-eyebrow {
    display: block;
    margin-bottom: 4px;
    color: var(--color-primary);
    font-size: 13px;
    font-weight: 700;
}

.page-heading h1 {
    margin: 0;
    color: var(--color-heading);
    font-size: 26px;
    line-height: 1.35;
}

.page-heading p {
    margin: 6px 0 0;
    color: var(--color-text-muted);
    font-size: 14px;
}

.profile-content {
    display: grid;
    grid-template-columns: 300px minmax(0, 1fr);
    align-items: start;
    gap: 26px;
}

/* ============ 左侧用户卡片 ============ */
.profile-summary {
    padding: 34px 28px 28px;
    border: 1px solid rgb(226 232 240 / 85%);
    border-radius: 18px;
    background: var(--color-surface);
    box-shadow: 0 12px 32px rgb(71 85 105 / 7%);
    text-align: center;
}

.avatar-area {
    position: relative;
    width: 112px;
    height: 112px;
    margin: 0 auto 18px;
}

.profile-avatar {
    display: block;
    width: 112px;
    height: 112px;
    border-radius: 50%;
    object-fit: cover;
    border: 5px solid #f5f6ff;
    box-shadow: 0 12px 28px rgb(99 102 241 / 16%);
}

.avatar-placeholder {
    display: grid;
    color: white;
    background: var(--color-primary);
    font-size: 30px;
    font-weight: 600;
    place-items: center;
}

.avatar-button {
    position: absolute;
    right: -2px;
    bottom: 4px;
    display: grid;
    width: 38px;
    height: 38px;
    border: 4px solid var(--color-surface);
    border-radius: 50%;
    color: white;
    background: var(--color-primary);
    box-shadow: 0 8px 18px rgb(99 102 241 / 25%);
    cursor: pointer;
    place-items: center;
}

.avatar-button:hover {
    transform: translateY(-1px);
}

.avatar-input {
    display: none;
}

.summary-name {
    margin: 0;
    color: var(--color-heading);
    font-size: 21px;
    line-height: 1.4;
}

.summary-email {
    margin: 5px 0 0;
    color: var(--color-text-muted);
    font-size: 14px;
    overflow-wrap: anywhere;
}

.summary-line {
    height: 1px;
    margin: 20px 0 17px;
    background: var(--color-border);
}

.avatar-help {
    margin: 0;
    color: var(--color-text-muted);
    font-size: 13px;
    line-height: 1.7;
}

.avatar-error {
    margin-top: 8px;
    text-align: center;
}

/* ============ 右侧设置面板 ============ */
.profile-panel {
    min-width: 0;
    min-height: 590px;
    overflow: hidden;
    border: 1px solid rgb(226 232 240 / 85%);
    border-radius: 18px;
    background: var(--color-surface);
    box-shadow: 0 12px 32px rgb(71 85 105 / 7%);
}

.profile-tabs {
    display: flex;
    min-height: 64px;
    gap: 32px;
    padding: 0 34px;
    border-bottom: 1px solid var(--color-border);
}

.profile-tabs button {
    position: relative;
    padding: 0 7px;
    border: 0;
    color: var(--color-text-muted);
    background: transparent;
    cursor: pointer;
    font-size: 16px;
    font-weight: 600;
}

.profile-tabs button::after {
    position: absolute;
    right: 0;
    bottom: -1px;
    left: 0;
    height: 2px;
    background: var(--color-primary);
    content: '';
    opacity: 0;
    transform: scaleX(0);
    transition:
        opacity 200ms ease-in-out,
        transform 200ms ease-in-out;
}

.profile-tabs button.is-active {
    color: var(--color-primary);
}

.profile-tabs button.is-active::after {
    opacity: 1;
    transform: scaleX(1);
}

/* ============ 表单样式 ============ */
.settings-form {
    padding: 32px 36px 36px;
}

.form-heading {
    margin-bottom: 30px;
}

.form-heading h2 {
    margin: 0;
    color: var(--color-heading);
    font-size: 21px;
}

.form-heading p {
    margin: 5px 0 0;
    color: var(--color-text-muted);
    font-size: 14px;
}

.field {
    max-width: 680px;
    margin-bottom: 22px;
}

.field label {
    display: block;
    margin-bottom: 8px;
    color: var(--color-heading);
    font-size: 14px;
    font-weight: 600;
}

.field input {
    width: 100%;
    min-height: 50px;
    padding: 11px 15px;
    border: 1px solid var(--color-border);
    border-radius: 12px;
    outline: none;
    color: var(--color-heading);
    background: #f7f8fc;
    transition:
        background 200ms ease-in-out,
        border-color 200ms ease-in-out,
        box-shadow 200ms ease-in-out;
}

.field input:focus {
    border-color: var(--color-hover-border);
    background: var(--color-surface);
    box-shadow: var(--shadow-focus);
}

.field input:disabled {
    color: #64748b;
    background: #eef1f6;
    cursor: not-allowed;
}

.field input[aria-invalid='true'] {
    border-color: rgb(196 71 91 / 35%);
    background: var(--color-message-error-background);
    box-shadow: 0 0 0 3px rgb(196 71 91 / 10%);
}

.field-help,
.field-error {
    margin: 6px 0 0;
    font-size: 12px;
    line-height: 1.5;
}

.field-help {
    color: #8a92a2;
}

.field-error {
    color: var(--color-message-error);
    font-weight: 600;
}

.form-actions {
    display: flex;
    justify-content: flex-end;
    max-width: 680px;
    padding-top: 10px;
}

.save-button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 132px;
    min-height: 48px;
    gap: 8px;
    padding: 9px 18px;
    border: 0;
    border-radius: 12px;
    color: white;
    background: var(--color-primary);
    box-shadow: 0 9px 20px rgb(99 102 241 / 22%);
    cursor: pointer;
    font-weight: 600;
}

.save-button:hover {
    box-shadow: 0 15px 30px rgb(99 102 241 / 34%);
    transform: translateY(-1px);
}

.save-button:disabled {
    cursor: wait;
    opacity: 0.7;
    transform: none;
}

.loading-icon {
    animation: loading-rotate 800ms linear infinite;
}

@keyframes loading-rotate {
    to {
        transform: rotate(360deg);
    }
}

/* ============ 手机和平板样式 ============ */
@media (max-width: 760px) {
    .profile-content {
        grid-template-columns: 1fr;
        gap: 16px;
    }

    .page-heading {
        margin-bottom: 16px;
    }

    .page-heading h1 {
        font-size: 23px;
    }

    .page-heading p {
        font-size: 13px;
    }

    .profile-summary {
        padding: 24px 20px;
    }

    .avatar-area,
    .profile-avatar {
        width: 96px;
        height: 96px;
    }

    .profile-tabs {
        gap: 20px;
        padding-inline: 20px;
    }

    .settings-form {
        padding: 23px 20px 25px;
    }

    .profile-panel {
        min-height: 0;
    }

    .field,
    .form-actions {
        max-width: none;
    }

    .save-button {
        width: 100%;
    }
}

/* ============ 重新设计后的账号设置布局 ============ */
.profile-page {
    width: min(1260px, 100%);
    margin: 0 auto;
}

.settings-shell {
    display: grid;
    grid-template-columns: 300px minmax(0, 1fr);
    min-height: var(--admin-page-min-height);
    overflow: hidden;
    border: 1px solid rgb(226 232 240 / 90%);
    border-radius: 20px;
    background: var(--color-surface);
    box-shadow: 0 14px 38px rgb(71 85 105 / 8%);
}

/* ============ 左侧账号信息 ============ */
.profile-summary {
    display: flex;
    min-width: 0;
    padding: 38px 24px 28px;
    border: 0;
    border-right: 1px solid var(--color-border);
    border-radius: 0;
    background: #fbfcff;
    box-shadow: none;
    flex-direction: column;
    text-align: center;
}

.account-card {
    padding: 0 8px 30px;
}

.avatar-area {
    width: 104px;
    height: 104px;
    margin-bottom: 16px;
    padding: 0;
    border: 0;
    border-radius: 50%;
    background: transparent;
    cursor: pointer;
    transition:
        box-shadow 200ms ease-in-out,
        transform 200ms ease-in-out;
}

.avatar-area:hover {
    box-shadow: 0 0 0 6px rgb(99 102 241 / 8%);
    transform: translateY(-2px);
}

.avatar-area:focus-visible {
    outline: none;
    box-shadow: 0 0 0 5px rgb(99 102 241 / 16%);
}

.profile-avatar {
    width: 104px;
    height: 104px;
    border: 4px solid white;
    box-shadow: 0 10px 26px rgb(99 102 241 / 17%);
}

.avatar-button {
    right: -3px;
    bottom: 1px;
    width: 36px;
    height: 36px;
}

.summary-name {
    font-size: 20px;
}

.summary-email {
    min-height: 22px;
    margin-top: 4px;
    font-size: 13px;
}

.avatar-help {
    margin-top: 18px;
    font-size: 12px;
}

.avatar-error {
    margin: 9px 0 0;
    font-size: 12px;
}

/* ============ 左侧设置导航 ============ */
.profile-tabs {
    display: grid;
    min-height: 0;
    gap: 7px;
    margin-top: 0;
    padding: 20px 0 0;
    border-top: 1px solid var(--color-border);
    border-bottom: 0;
}

.profile-tabs button {
    display: grid;
    grid-template-columns: 22px 1fr 16px;
    align-items: center;
    min-height: 48px;
    gap: 10px;
    padding: 11px 14px;
    border-radius: 12px;
    font-size: 14px;
    text-align: left;
    transition:
        color 220ms ease-in-out,
        background 220ms ease-in-out,
        box-shadow 220ms ease-in-out,
        transform 220ms ease-in-out;
}

.profile-tabs button::after {
    display: none;
}

.profile-tabs button>i:first-child {
    font-size: 17px;
    text-align: center;
}

.profile-tabs button.is-active {
    color: var(--color-primary);
    background: rgb(99 102 241 / 10%);
    box-shadow: inset 3px 0 0 var(--color-primary);
}

.profile-tabs button:not(.is-active):hover {
    color: #4f5668;
    background: rgb(99 102 241 / 5%);
    transform: translateX(2px);
}

.tab-arrow {
    font-size: 12px;
    opacity: 0;
    transform: translateX(-4px);
    transition:
        opacity 180ms ease-in-out,
        transform 180ms ease-in-out;
}

.profile-tabs button.is-active .tab-arrow {
    opacity: 1;
    transform: translateX(0);
}

/* ============ 右侧表单区域 ============ */
.profile-panel {
    min-width: 0;
    min-height: 0;
    overflow: visible;
    border: 0;
    border-radius: 0;
    box-shadow: none;
}

.settings-form {
    padding: 46px 52px 44px;
}

.form-heading {
    display: flex;
    align-items: center;
    max-width: 720px;
    gap: 14px;
    margin-bottom: 36px;
    padding-bottom: 24px;
    border-bottom: 1px solid var(--color-border);
}

.heading-icon {
    display: grid;
    flex: 0 0 auto;
    width: 44px;
    height: 44px;
    border-radius: 13px;
    color: var(--color-primary);
    background: rgb(99 102 241 / 10%);
    font-size: 19px;
    place-items: center;
}

.form-heading h2 {
    font-size: 22px;
}

.form-heading p {
    margin-top: 4px;
    font-size: 13px;
}

.field {
    max-width: 720px;
    margin-bottom: 24px;
}

.field label {
    margin-bottom: 9px;
    font-size: 14px;
}

.field input {
    min-height: 52px;
    border-color: #dfe4ee;
    border-radius: 11px;
    background: #fafbfe;
    font-size: 14px;
}

.field input:disabled {
    background: #f0f2f6;
}

/* ============ 密码输入框 ============ */
.password-input {
    position: relative;
}

.password-input input {
    padding-right: 48px;
}

.password-input button {
    position: absolute;
    top: 50%;
    right: 8px;
    display: grid;
    width: 36px;
    height: 36px;
    padding: 0;
    border: 0;
    border-radius: 9px;
    color: #7b8495;
    background: transparent;
    cursor: pointer;
    transform: translateY(-50%);
    place-items: center;
}

.password-input button:hover {
    color: var(--color-primary);
    background: rgb(99 102 241 / 8%);
}

.password-input button:focus-visible {
    outline: none;
    box-shadow: 0 0 0 3px rgb(99 102 241 / 14%);
}

.password-input button i {
    font-size: 17px;
    line-height: 1;
}

.field-help,
.field-error {
    font-size: 13px;
}

.security-tip {
    display: flex;
    align-items: flex-start;
    max-width: 720px;
    gap: 10px;
    margin: 2px 0 24px;
    padding: 13px 15px;
    border-radius: 11px;
    color: #596274;
    background: #f5f7fb;
    font-size: 13px;
    line-height: 1.6;
}

.security-tip i {
    margin-top: 1px;
    color: var(--color-primary);
}

.form-actions {
    justify-content: flex-start;
    max-width: 720px;
    padding-top: 4px;
}

.save-button {
    min-width: 138px;
    min-height: 46px;
    border-radius: 11px;
    box-shadow: 0 8px 18px rgb(99 102 241 / 20%);
}

/* ============ 小屏幕布局 ============ */
@media (max-width: 920px) {
    .settings-shell {
        grid-template-columns: 250px minmax(0, 1fr);
    }

    .profile-summary {
        padding-inline: 18px;
    }

    .settings-form {
        padding: 38px 32px;
    }
}

@media (max-width: 760px) {
    .settings-shell {
        display: block;
        min-height: 0;
    }

    .profile-summary {
        padding: 28px 20px 18px;
        border-right: 0;
        border-bottom: 1px solid var(--color-border);
    }

    .account-card {
        padding-bottom: 20px;
    }

    .profile-tabs {
        display: grid;
        grid-template-columns: 1fr 1fr;
        padding-top: 14px;
    }

    .profile-tabs button {
        grid-template-columns: 20px 1fr;
        text-align: center;
    }

    .tab-arrow {
        display: none;
    }

    .settings-form {
        padding: 28px 20px 30px;
    }

    .form-heading {
        margin-bottom: 28px;
        padding-bottom: 20px;
    }

    .save-button {
        width: 100%;
    }
}

@media (prefers-reduced-motion: reduce) {

    *,
    *::before,
    *::after {
        transition-duration: 0.01ms !important;
        animation-duration: 0.01ms !important;
    }
}

/* ============ 个人设置 Tab 使用全站字体和悬浮色 ============ */
.profile-tabs button {
    color: var(--color-tab-text);
    font-family: inherit;
    font-size: var(--font-size-tab);
    font-weight: var(--font-weight-tab)
}

.profile-tabs button:not(.is-active):hover {
    color: var(--color-tab-hover);
    background: var(--color-tab-hover-background)
}

/* ============ 本阶段统一个人资料页面视觉规范 ============ */
.profile-page {
    font-size: var(--font-size-body);
}

.page-heading {
    margin-bottom: var(--space-5);
    padding-top: 0;
}

.page-heading h1 {
    font-size: var(--font-size-page-title);
    font-weight: 600;
}

.page-heading p {
    margin-top: var(--space-1);
    font-size: var(--font-size-secondary);
}

.settings-shell {
    border-color: var(--color-border);
    border-radius: var(--radius-panel);
    box-shadow: var(--shadow-card);
}

.profile-summary {
    padding: var(--space-8) var(--space-6) var(--space-6);
    background: var(--color-surface-muted);
}

.account-card {
    padding-bottom: var(--space-6);
}

.avatar-area {
    margin-bottom: var(--space-4);
    transition: box-shadow 180ms ease-in-out;
}

.avatar-area:hover {
    box-shadow: var(--shadow-focus);
    transform: none;
}

.avatar-area:focus-visible {
    box-shadow: var(--shadow-focus);
}

.profile-avatar {
    box-shadow: var(--shadow-card-hover);
}

.avatar-button {
    width: var(--control-height-default);
    height: var(--control-height-default);
    box-shadow: var(--shadow-card);
}

.avatar-button:hover {
    box-shadow: var(--shadow-card-hover);
    transform: none;
}

.summary-name {
    font-size: var(--font-size-card-title);
    font-weight: 600;
}

.summary-email {
    font-size: var(--font-size-secondary);
}

.avatar-help,
.avatar-error {
    font-size: var(--font-size-caption);
}

.profile-tabs {
    gap: var(--space-2);
    padding-top: var(--space-5);
}

.profile-tabs button {
    min-height: var(--control-height-large);
    gap: var(--space-2);
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius-control);
    font-size: var(--font-size-body);
    transition: color 180ms ease-in-out, background-color 180ms ease-in-out, box-shadow 180ms ease-in-out;
}

.profile-tabs button.is-active {
    box-shadow: inset 3px 0 0 var(--color-primary), var(--shadow-navigation-active);
}

.profile-tabs button:not(.is-active):hover {
    transform: none;
}

.profile-tabs button>i:first-child {
    font-size: var(--font-size-card-title);
}

.settings-form {
    padding: var(--space-10) var(--space-10);
}

.form-heading {
    gap: var(--space-3);
    margin-bottom: var(--space-8);
    padding-bottom: var(--space-5);
}

.heading-icon {
    border-radius: var(--radius-control);
    font-size: var(--font-size-section-title);
}

.form-heading h2 {
    font-size: var(--font-size-section-title);
    font-weight: 600;
}

.form-heading p {
    margin-top: var(--space-1);
    font-size: var(--font-size-secondary);
}

.field {
    margin-bottom: var(--space-5);
}

.field label {
    margin-bottom: var(--space-2);
    font-size: var(--font-size-body);
}

.field input {
    min-height: var(--control-height-large);
    padding: 0 var(--space-3);
    border-radius: var(--radius-control);
    font-size: var(--font-size-body);
}

.field input:focus,
.password-input button:focus-visible {
    box-shadow: var(--shadow-focus);
}

.password-input button {
    width: var(--control-height-default);
    height: var(--control-height-default);
    border-radius: var(--radius-small);
}

.password-input button i {
    font-size: var(--font-size-card-title);
}

.field-help,
.field-error {
    font-size: var(--font-size-caption);
}

.security-tip {
    gap: var(--space-2);
    margin-bottom: var(--space-6);
    padding: var(--space-3) var(--space-4);
    border-radius: var(--radius-control);
    font-size: var(--font-size-secondary);
}

.save-button {
    min-height: var(--control-height-large);
    gap: var(--space-2);
    padding: 0 var(--space-4);
    border-radius: var(--radius-control);
    box-shadow: var(--shadow-card);
    font-size: var(--font-size-body);
}

.save-button:hover {
    box-shadow: var(--shadow-card-hover);
    transform: none;
}

@media (max-width: 920px) {
    .profile-summary {
        padding-inline: var(--space-5);
    }

    .settings-form {
        padding: var(--space-8) var(--space-6);
    }
}

@media (max-width: 760px) {
    .profile-summary {
        padding: var(--space-6) var(--space-4) var(--space-4);
    }

    .profile-tabs {
        gap: var(--space-2);
        padding-top: var(--space-3);
    }

    .profile-tabs button {
        min-height: var(--control-height-large);
    }

    .settings-form {
        padding: var(--space-6) var(--space-4);
    }

    .form-heading {
        margin-bottom: var(--space-6);
        padding-bottom: var(--space-4);
    }

    .save-button {
        min-height: var(--control-height-large);
    }
}
</style>
