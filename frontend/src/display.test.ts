import { describe, expect, it } from 'vitest'
import { defaultDisplay, makeComponent, moveComponent, prepareDisplay } from './display'

describe('display configuration', () => {
  it('keeps legacy sections unmanaged and promotes explicit management without mutating the input', () => {
    const legacy = defaultDisplay()
    expect(prepareDisplay(legacy).schema_version).toBe(1)
    expect(prepareDisplay(legacy)).not.toHaveProperty('windowInterceptionConfig')
    const extended = {
      ...legacy,
      windowInterceptionConfig: { rules: [] },
      pluginConfig: { plugins: { 'org.example.clock': { enabled: false } } },
    }
    const draft = prepareDisplay(extended)
    expect(draft.schema_version).toBe(2)
    expect(extended.schema_version).toBe(1)
    expect(draft.pluginConfig?.plugins['org.example.clock']?.enabled).toBe(false)
    delete draft.pluginConfig
    delete draft.windowInterceptionConfig
    expect(prepareDisplay(draft)).not.toHaveProperty('pluginConfig')
  })
  it('preserves explicit false as a managed v4 setting', () => {
    const config = prepareDisplay({ ...defaultDisplay(), automaticUpdates: false })
    expect(config.schema_version).toBe(4)
    expect(config.automaticUpdates).toBe(false)
    delete config.automaticUpdates
    expect(prepareDisplay(config)).not.toHaveProperty('automaticUpdates')
  })
  it('keeps v5 instance parameters and reminder defaults with automatic updates', () => {
    const config = defaultDisplay()
    const component = makeComponent('org.example.clock/display')
    component.settings = { label: '值日', visible: false }
    config.courseBarConfig.components.push(component)
    config.reminderConfig = { enable: false, advanceMinutes: 12 }
    config.automaticUpdates = false
    const draft = prepareDisplay(config)
    expect(draft.schema_version).toBe(5)
    expect(draft.reminderConfig).toMatchObject({ enable: false, advanceMinutes: 12, classStarted: true })
    expect(draft.courseBarConfig.components.at(-1)).toEqual(component)
    delete draft.reminderConfig
    expect(prepareDisplay(draft).schema_version).toBe(5)
    draft.courseBarConfig.components.pop()
    expect(prepareDisplay(draft).schema_version).toBe(4)
  })
  it('keeps component identities while reordering and does not move outside bounds', () => {
    const config = defaultDisplay(),
      before = config.courseBarConfig.components.map((c) => c.instanceId)
    moveComponent(config, 0, -1)
    expect(config.courseBarConfig.components.map((c) => c.instanceId)).toEqual(before)
    moveComponent(config, 0, 1)
    expect(config.courseBarConfig.components.map((c) => c.instanceId)).toEqual([
      before[1],
      before[0],
      before[2],
    ])
  })
  it('creates independent component IDs and keeps local-only settings out of payload', () => {
    expect(makeComponent('builtin/date').instanceId).not.toEqual(makeComponent('builtin/date').instanceId)
    const config = defaultDisplay()
    expect(config.courseBarConfig).not.toHaveProperty('uiAccessEnabled')
    expect(config.desktopCountdownConfig).not.toHaveProperty('screenName')
    expect(config).not.toHaveProperty('pluginConfig')
  })
})

it('uses v6 only when sound management is enabled', () => {
  const config = defaultDisplay()
  config.reminderConfig = { audio: { started: { sound: 'soft', soundEnabled: true } } }
  const draft = prepareDisplay(config)
  expect(draft.schema_version).toBe(6)
  delete draft.reminderConfig!.audio
  expect(prepareDisplay(draft).schema_version).toBe(5)
})
