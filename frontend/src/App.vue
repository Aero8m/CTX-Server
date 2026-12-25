<script setup lang="ts">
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
  { path: '/home', label: '工作台', icon: House },
  { path: '/profiles', label: '我的课表', icon: Calendar },
  { path: '/display', label: '我的配置', icon: Setting },
  { path: '/devices', label: '教室设备', icon: Monitor },
  { path: '/releases', label: '发布记录', icon: Upload },
  { path: '/plugins', label: '插件市场', icon: Grid },
  { path: '/guide', label: '使用帮助', icon: Reading },
]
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
            v-for="link in links"
            :key="link.path"
            :to="link.path"
            :class="{
              active:
                route.path.startsWith(link.path) || (link.path === '/releases' && route.path === '/publish'),
            }"
          >
            <el-icon><component :is="link.icon" /></el-icon>{{ link.label }}
          </router-link>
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
