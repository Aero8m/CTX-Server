import type { Device, Group, Release } from './types'
import { operationActionLabels } from './types'
import type { ShareView } from './wire'

export type Permission = Device['permissions'][number]
export type ShareTarget = { name: string; device_id?: string; group_id?: string; edit?: ShareView }

export const permissionLabels: Record<Permission, string> = {
  ...operationActionLabels,
  view_details: '设备详情',
  view_telemetry: '运行状态',
  view_calendar: '当前课表',
  view_operations: '操作记录',
  view_receipts: '同步回执',
  publish_profile: '发布课表',
  publish_risky: '发布高风险自动化',
  publish_display: '发布展示配置',
  rollback: '回滚自己的发布',
  screen: '截取屏幕',
  rename_device: '重命名设备',
}
export const scheduleActions = ['reschedule', 'swap', 'substitute', 'clear', 'restore'] as const
const read: Permission[] = ['view_details', 'view_telemetry', 'view_calendar', 'view_receipts']
const publish: Permission[] = ['publish_profile', 'publish_display', 'rollback']
const remote: Permission[] = ['notify', 'restart_app', 'activate_cloud']
const system: Permission[] = ['update_app', 'install_plugin', 'shutdown_system', 'restart_system']
export const tools: Permission[] = ['view_calendar', 'run_rule', ...remote, ...system, 'screen']
export const sensitive: Permission[] = ['screen', 'run_rule', 'publish_risky', ...system]
export const categories: { name: string; items: Permission[] }[] = [
  { name: '查看', items: [...read, 'view_operations'] },
  { name: '发布', items: [...publish, 'publish_risky'] },
  { name: '临时调课', items: [...scheduleActions] },
  { name: '远程控制', items: [...remote, 'run_rule', 'screen'] },
  { name: '系统管理', items: system },
  { name: '设备管理', items: ['rename_device'] },
]
export const presets: Record<string, Permission[]> = {
  仅查看: read,
  任课教师: [...read, ...scheduleActions, 'notify'],
  教室管理员: [...read, 'view_operations', ...publish, ...scheduleActions, ...remote],
  全部可授权权限: categories.flatMap((c) => c.items),
}
export function permissionText(values: Permission[]) {
  return values.map((p) => permissionLabels[p]).join('、')
}
export function groupLabel(group: Group) {
  return group.is_owner ? group.name : `${group.name} · 来自 ${group.owner_username}`
}
export function sourceLabel(device: Device) {
  return device.is_owner
    ? '我的设备'
    : `来自 ${device.owner_username} · ${device.share_sources.map((s) => (s === 'group' ? '分组' : '单台')).join('及')}共享`
}
export function canPublish(device: Device) {
  return (
    !device.revoked_at && device.permissions.some((p) => p === 'publish_profile' || p === 'publish_display')
  )
}
export function canRollback(devices: Device[], release: Release) {
  const kinds = release.versions.map((v) => v.kind)
  const automatic = release.versions.some((v) => v.requires_update_permission)
  return devices.some((d) => canReceive(d, kinds, true, automatic))
}
export function canReceive(device: Device, kinds: string[], rollback: boolean, automatic: boolean) {
  return (
    !device.revoked_at &&
    (!rollback || device.permissions.includes('rollback')) &&
    (!automatic || device.permissions.includes('update_app')) &&
    kinds.every((kind) =>
      device.permissions.includes(kind === 'profile' ? 'publish_profile' : 'publish_display'),
    )
  )
}
