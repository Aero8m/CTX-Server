export interface FlowNode {
  type?: string
  event?: string
  a?: string
  b?: string
  c?: string
  op?: string
  save?: string
  steps?: FlowNode[]
  tests?: FlowNode[]
  else?: FlowNode[]
  plugin?: string
  id?: string
  args?: Record<string, unknown>
  legacy?: boolean
  version?: number
  [key: string]: unknown
}
export type Options = Record<string, [string, ...string[]]>
export const events: Options = {
  schedule: ['课表或固定时刻'],
  date: ['指定日期', '日期 yyyy-MM-dd'],
  interval: ['周期触发', '间隔（秒）'],
  first: ['首节课开始'],
  last: ['末节课结束'],
  break: ['进入课间'],
  start: ['应用启动'],
  exit: ['应用退出'],
  switch: ['切换到此档案'],
  lock: ['锁屏'],
  unlock: ['解锁'],
  sleep: ['系统休眠'],
  wake: ['系统唤醒'],
  opened: ['程序启动', '程序名（含 .exe）'],
  closed: ['程序退出', '程序名（含 .exe）'],
  fullscreen: ['进入全屏', '程序名（含 .exe）'],
  manual: ['手动触发', '全局快捷键（可选，如 Ctrl+Alt+M）'],
}
export const actions: Options = {
  notify: ['发送提醒', '正文', '标题（可选）', '显示秒数（默认 5）'],
  cmd: ['CMD', '命令'],
  powershell: ['PowerShell', '命令'],
  launch: ['启动程序', '程序路径', '参数', '工作目录'],
  open: ['打开文件或网址', '路径或网址'],
  beep: ['播放系统铃声'],
  speech: ['语音播报', '播报文本'],
  volume: ['系统音量', '音量 0～100'],
  mute: ['静音'],
  unmute: ['取消静音'],
  lock: ['锁定电脑'],
  shutdown: ['关机'],
  restart: ['重启电脑'],
  show: ['显示窗口', '程序名（含 .exe）'],
  hide: ['隐藏窗口', '程序名（含 .exe）'],
  minimize: ['最小化窗口', '程序名（含 .exe）'],
  close: ['关闭窗口', '程序名（含 .exe）'],
  barOn: ['显示课程条'],
  barOff: ['隐藏课程条'],
  timerOn: ['显示桌面倒计时'],
  timerOff: ['隐藏桌面倒计时'],
  switch: ['切换档案', '档案 ID'],
  get: ['HTTP GET', '网址', '请求头（JSON 对象）'],
  post: ['HTTP POST', '网址', '请求头（JSON 对象）', '请求体'],
  set: ['设置变量', '变量名', '值（可用 {结果}）'],
  wait: ['等待', '秒数'],
  if: ['条件分支'],
  loop: ['重复执行', '次数（1～100）'],
  stop: ['结束流程'],
}
export const conditions: Options = {
  all: ['全部满足 AND'],
  any: ['任一满足 OR'],
  not: ['取反 NOT'],
  科目: ['科目', '比较值'],
  节次: ['节次', '比较值'],
  星期: ['来源星期', '星期（1～7）'],
  日期: ['日期', '日期 yyyy-MM-dd'],
  时间: ['时间', '时间 HH:mm:ss'],
  成功: ['上一步成功', '1 成功 / 0 失败'],
  结果: ['上一步结果', '比较值'],
  code: ['退出码或 HTTP 状态码', '比较值'],
  var: ['变量', '比较值', '变量名'],
}

export function walkFlow(node: FlowNode | undefined, visit: (n: FlowNode) => void) {
  if (!node) return
  visit(node)
  for (const group of [node.steps, node.tests, node.else])
    if (Array.isArray(group)) for (const child of group) walkFlow(child, visit)
}

export function subjectNodes(flow?: FlowNode) {
  const result: FlowNode[] = []
  walkFlow(flow, (node) => {
    if (node.type === '科目') result.push(node)
  })
  return result
}

export function riskLabels(types: string[]) {
  return types.map(type => type === 'plugin' ? '插件扩展' : actions[type]?.[0] ?? type).join('、')
}
