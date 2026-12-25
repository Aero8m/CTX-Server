<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Monitor,
  Calendar,
  House,
  Upload,
  Setting,
  Reading,
  Grid,
  User,
  SwitchButton,
  MoreFilled,
  ArrowRight,
} from '@element-plus/icons-vue'
import AppearancePanel from './components/AppearancePanel.vue'
import { useConsoleTheme } from './theme'
import { useAuth } from './store'
import appIcon from './assets/classtopland-next.png'
const auth = useAuth(),
  route = useRoute(),
  router = useRouter()
useConsoleTheme(auth)
const links = [
  { path: '/home', label: '工作台', shortLabel: '工作台', desc: '', icon: House },
  { path: '/profiles', label: '我的课表', shortLabel: '课表', desc: '', icon: Calendar },
  { path: '/display', label: '我的配置', shortLabel: '配置', desc: '', icon: Setting },
  { path: '/devices', label: '教室设备', shortLabel: '教室', desc: '', icon: Monitor },
  { path: '/releases', label: '发布记录', shortLabel: '发布', desc: '查看每次更新送达哪些教室', icon: Upload },
  { path: '/plugins', label: '插件市场', shortLabel: '插件', desc: '浏览和下载插件', icon: Grid },
  { path: '/guide', label: '使用帮助', shortLabel: '帮助', desc: '按正在做的事情查找答案', icon: Reading },
]
const primaryLinks = links.slice(0, 4)
const moreLinks = links.slice(4)
const moreOpen = ref(false)
const mobileQuery = typeof window !== 'undefined' ? window.matchMedia('(max-width: 720px)') : null
const isMobile = ref(mobileQuery?.matches ?? false)
function syncMobile(event?: MediaQueryListEvent) {
  isMobile.value = event ? event.matches : (mobileQuery?.matches ?? false)
  if (!isMobile.value) moreOpen.value = false
}
onMounted(() => mobileQuery?.addEventListener('change', syncMobile))
onUnmounted(() => mobileQuery?.removeEventListener('change', syncMobile))
watch(
  () => route.path,
  () => {
    moreOpen.value = false
  },
)
const isLinkActive = (path: string) =>
  route.path.startsWith(path) || (path === '/releases' && route.path === '/publish')
const isMoreActive = computed(() => moreLinks.some((link) => isLinkActive(link.path)))
const visibleNavLinks = computed(() => (isMobile.value ? primaryLinks : links))
async function logout() {
  if (route.path !== '/home') {
    const failure = await router.push('/home')
    if (failure) return
  }
  try {
    await auth.logout()
    await router.push('/login')
  } catch {
    /* The request layer reports a failed logout. */
  }
}
</script>
<template>
  <main v-if="!auth.account && route.meta.public" class="main">
    <header class="page-header">
      <div>
        <h1>{{ route.meta.title }}</h1>
        <p>{{ route.meta.caption }}</p>
      </div>
      <router-link :to="{ path: '/login', query: { from: 'plugins' } }" class="workspace-badge">
        登录或注册
      </router-link>
    </header>
    <router-view :key="route.path" />
  </main>
  <router-view v-else-if="!auth.account" v-slot="{ Component }">
    <Transition name="page" mode="out-in" appear>
      <div v-if="Component" :key="route.path"><component :is="Component" /></div>
    </Transition>
  </router-view>
  <div v-else class="shell">
    <header class="topbar">
      <div class="topbar-inner">
        <router-link to="/home" class="brand" aria-label="ClassTopLand Next">
          <img class="brand-icon" :src="appIcon" alt="" width="36" height="36" />
          <span class="brand-name">ClassTopLand Next</span>
        </router-link>
        <nav class="primary-nav" aria-label="主要导航">
          <router-link
            v-for="link in visibleNavLinks"
            :key="link.path"
            :to="link.path"
            :aria-label="isMobile ? link.label : undefined"
            :class="{ active: isLinkActive(link.path) }"
          >
            <el-icon><component :is="link.icon" /></el-icon>{{ isMobile ? link.shortLabel : link.label }}
          </router-link>
          <button
            v-if="isMobile"
            type="button"
            class="nav-more-btn"
            :class="{ active: isMoreActive || moreOpen }"
            aria-haspopup="dialog"
            :aria-expanded="moreOpen"
            @click="moreOpen = true"
          >
            <el-icon><MoreFilled /></el-icon>更多
          </button>
        </nav>
        <div class="topbar-account">
          <AppearancePanel :key="auth.account.id" :account="auth.account" />
          <router-link to="/account" aria-label="账号设置" title="账号设置">
            <el-icon><User /></el-icon>
            <span class="topbar-username">{{ auth.account.username }}</span>
          </router-link>
          <el-button text :icon="SwitchButton" aria-label="退出登录" title="退出登录" @click="logout" />
        </div>
      </div>
    </header>
    <el-dialog v-if="isMobile" v-model="moreOpen" title="更多功能" append-to-body>
      <nav class="more-sheet-list" aria-label="更多导航">
        <router-link
          v-for="link in moreLinks"
          :key="link.path"
          :to="link.path"
          class="more-sheet-item"
          :class="{ active: isLinkActive(link.path) }"
          @click="moreOpen = false"
        >
          <span class="more-sheet-icon"><el-icon><component :is="link.icon" /></el-icon></span>
          <span class="more-sheet-text">
            <strong>{{ link.label }}</strong>
            <small>{{ link.desc }}</small>
          </span>
          <el-icon class="more-sheet-arrow"><ArrowRight /></el-icon>
        </router-link>
      </nav>
    </el-dialog>
    <main class="main">
      <router-view v-slot="{ Component, route: pageRoute }">
        <Transition name="page" mode="out-in" appear>
          <div v-if="Component" :key="pageRoute.path" class="page-content">
            <header class="page-header">
              <div>
                <div class="eyebrow">CLASSTOPLAND NEXT / CONSOLE</div>
                <h1>{{ pageRoute.meta.title }}</h1>
                <p>{{ pageRoute.meta.caption }}</p>
              </div>
              <router-link to="/guide" class="workspace-badge workspace-badge--optional">需要帮助？</router-link>
            </header>
            <component :is="Component" />
          </div>
        </Transition>
      </router-view>
    </main>
  </div>
</template>
