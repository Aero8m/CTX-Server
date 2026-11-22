import { dump, JSON_SCHEMA, load } from 'js-yaml'
import { MODE_LABELS, newId, newProfile, weekdayName } from './profile'
import type { DaySchedule, NativeProfile, WeekSchedule } from './wire'

const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const lossy = '完整备份请使用原生 JSON。'
type Format = 'tables' | 'cses'

function object(value: unknown): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value))
    throw new Error('课表文件包含无效对象')
  return value as Record<string, unknown>
}

function array(value: unknown, name: string, limit = 1000): unknown[] {
  if (!Array.isArray(value) || value.length > limit) throw new Error(`${name}必须为数组，最多 ${limit} 项`)
  return value
}

function text(value: unknown, name: string, optional = false): string {
  if (value === undefined && optional) return ''
  if (typeof value !== 'string') throw new Error(`${name}必须为文本`)
  return value
}

function time(value: unknown, format: Format): string {
  const input = text(value, '课程时间')
  const pattern = format === 'tables' ? /^\d{2}:\d{2}$/ : /^\d{2}:\d{2}(:\d{2})?$/
  if (!pattern.test(input)) throw new Error('课程时间格式无效')
  return input.length === 5 ? input + ':00' : input
}

export function importProfileFile(
  source: string,
  filename: string,
): { content: unknown; warnings: string[] } {
  const yaml = /\.ya?ml$/i.test(filename)
  const root = object(yaml ? load(source, { schema: JSON_SCHEMA }) : JSON.parse(source))
  const warnings: string[] = []
  if (!yaml && !days.some((day) => Object.hasOwn(root, day))) return { content: root, warnings }
  const content = newProfile(filename.replace(/\.[^.]+$/, '').slice(0, 100) || '导入课表')
  const profile = content.profile
  profile.schedules = []
  if (yaml) {
    if (root.version !== 1) throw new Error('仅支持 CSES v1')
    profile.subjects = array(root.subjects, '科目').map((value) => {
      const item = object(value)
      return {
        name: text(item.name, '科目名称'),
        simplifiedName: text(item.simplified_name, '科目简称', true),
        teacher: text(item.teacher, '教师', true),
      }
    })
    for (const value of array(root.schedules, '日课表', 700)) {
      const row = object(value)
      const enableDay = row.enable_day
      const mode = row.weeks
      if (mode !== 'all' && mode !== 'odd' && mode !== 'even')
        throw new Error('周模式必须为 all、odd 或 even')
      if (typeof enableDay !== 'number' || !Number.isInteger(enableDay) || enableDay < 1 || enableDay > 7)
        throw new Error('星期必须为 1–7')
      let week = profile.schedules.find(
        (week) => week.mode === mode && !week.daySchedules.some((day) => day.enableDay === enableDay),
      )
      if (!week) {
        const count = profile.schedules.filter((item) => item.mode === mode).length
        week = {
          id: newId('week'),
          mode,
          name: MODE_LABELS[mode] + (count ? `（${count + 1}）` : ''),
          daySchedules: [],
        }
        profile.schedules.push(week)
      }
      const classes = array(row.classes, '课程').map((value) => {
        const course = object(value)
        return {
          subject: text(course.subject, '科目'),
          startTime: time(course.start_time, 'cses'),
          endTime: time(course.end_time, 'cses'),
        }
      })
      week.daySchedules.push({ name: text(row.name, '日课表名称'), enableDay, classes })
    }
    warnings.push('CSES 保留科目、星期和周模式。学期日期、时间线、提醒及临时安排需另行备份。')
  } else {
    const appendix = root.appendixTables === undefined ? {} : object(root.appendixTables)
    if (Object.values(appendix).some((value) => !Array.isArray(value) || value.length > 0))
      throw new Error('旧版非空附加课表需先转换为常规周课表')
    const subjects = new Set<string>()
    const daySchedules: DaySchedule[] = days.map((key, index) => ({
      name: weekdayName(index + 1),
      enableDay: index + 1,
      classes: array(root[key] ?? [], key).map((value) => {
        const course = object(value)
        const subject = text(course.name, '科目').trim()
        subjects.add(subject)
        return { subject, startTime: time(course.start, 'tables'), endTime: time(course.end, 'tables') }
      }),
    }))
    profile.schedules.push({ id: newId('week'), name: '常规课表', mode: 'all', daySchedules })
    profile.subjects = [...subjects].map((name) => ({ name, simplifiedName: '', teacher: '' }))
    warnings.push('旧版 tables.json 保留每周课程及分钟精度，缺失的档案信息使用默认值。')
  }
  const missing = new Set(
    profile.schedules
      .flatMap((week) => week.daySchedules.flatMap((day) => day.classes.map((course) => course.subject)))
      .filter((name) => !profile.subjects.some((item) => item.name === name)),
  )
  if (missing.size) {
    profile.subjects.push(...[...missing].map((name) => ({ name, simplifiedName: '', teacher: '' })))
    warnings.push(`已补齐课程中使用的 ${missing.size} 个未登记科目。`)
  }
  return { content, warnings }
}

export function exportProfileFile(content: NativeProfile, format: Format, week?: WeekSchedule) {
  const profile = content.profile
  if (format === 'cses') {
    const schedules = profile.schedules.flatMap((item) =>
      item.daySchedules.map((day) => ({
        name: day.name,
        enable_day: day.enableDay,
        weeks: item.mode,
        classes: day.classes.map((course) => ({
          subject: course.subject,
          start_time: course.startTime,
          end_time: course.endTime,
        })),
      })),
    )
    const subjects = profile.subjects.map((item) => ({
      name: item.name,
      simplified_name: item.simplifiedName ?? '',
      teacher: item.teacher ?? '',
    }))
    return {
      filename: 'profile.yaml',
      contents: dump({ version: 1, subjects, schedules }, { noRefs: true }),
      notice:
        '保留科目资料、周模式、星期与课程时段。档案名称、课表 ID、时间线、学期日期、提醒和临时安排会省略。' +
        lossy,
    }
  }
  if (!week) throw new Error('请选择要导出的周课表')
  const rows = Object.fromEntries(
    days.map((key, index) => {
      const courses = week.daySchedules.find((day) => day.enableDay === index + 1)?.classes ?? []
      return [
        key,
        courses.map((course) => {
          const start = course.startTime.slice(0, 5)
          const end = course.endTime.slice(0, 5)
          if (start >= end) throw new Error(`${course.subject}截去秒后结束时间无效，无法导出`)
          return { name: course.subject, start, end }
        }),
      ]
    }),
  )
  return {
    filename: 'tables.json',
    contents: JSON.stringify({ ...rows, appendixTables: {} }, null, 2),
    notice:
      `保留「${week.name}」的课程科目及分钟精度。单双周、其他周课表、科目资料、时间线、提醒和临时安排会省略。` +
      lossy,
  }
}
