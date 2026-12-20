import type { OperationView, PluginMarketReleaseDownload } from './wire'

export interface MarketSelection {
  pluginId: string
  release: PluginMarketReleaseDownload
}

export type Kind = 'profile' | 'display_config'
export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
export type {
  AccountView as Account,
  GroupView as Group,
  ChannelView as Channel,
  DeviceView as Device,
  ReceiptView as Receipt,
  ResourceView as Resource,
  VersionView as Version,
  TargetView as Target,
  ReleaseView as Release,
  PreviewView as Preview,
} from './wire'
export const kindLabel = (kind: string) => (kind === 'profile' ? '课表档案' : '客户端配置')
export const statusLabel = (status: string) =>
  ({ pending: '等待同步', applied: '已生效', failed: '应用失败', blocked: '需要处理' })[status] || status
export const operationActionLabels: Record<OperationView['action'], string> = {
  reschedule: '调休',
  clear: '当天置空',
  swap: '换课',
  substitute: '代课',
  restore: '恢复',
  notify: '发送教室通知',
  restart_app: '重启应用',
  activate_cloud: '切换到云端档案',
  shutdown_system: '关闭 Windows',
  restart_system: '重启 Windows',
  run_rule: '执行自动化',
  update_app: '远程更新',
  install_plugin: '远程安装插件',
}
const operationStatuses: Record<OperationView['status'], string> = {
  pending: '待同步',
  running: '执行中',
  blocked: '暂时阻塞',
  applied: '已生效',
  conflict: '冲突',
  expired: '已过期',
  failed: '执行失败',
  accepted: 'Windows 已接受请求',
  restarting: '等待重启签到',
  updating: '更新中',
  up_to_date: '已是最新版',
}
export function operationStatusLabel(operation: OperationView) {
  if (operation.action === 'install_plugin' && operation.status === 'applied') return '已安装'
  if (operation.action === 'update_app') {
    if (operation.status === 'applied') return '已更新'
    if (operation.status === 'expired' && operation.target_build) return '超时未确认'
    if (operation.status === 'expired') return '未开始，已过期'
    if (operation.status === 'pending') return '待执行'
  }
  return operationStatuses[operation.status]
}
export const formatTime = (value: string | null) =>
  value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '尚未连接'
