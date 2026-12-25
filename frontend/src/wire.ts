/* Generated from contracts/openapi.json; run npm run contracts. */

export type FieldUsername = string
export type FieldPassword = string
export type FieldCaptchaId = string | null
export type FieldCaptchaAnswer = string | null
export type FieldColor = string
export type FieldMode = 'system' | 'light' | 'dark'
export type FieldOldPassword = string
export type FieldNewPassword = string
/**
 * @minItems 1
 * @maxItems 24
 */
export type FieldPermissions = [
  (
    | 'view_details'
    | 'view_telemetry'
    | 'view_calendar'
    | 'view_operations'
    | 'view_receipts'
    | 'publish_profile'
    | 'publish_display'
    | 'publish_risky'
    | 'run_rule'
    | 'rollback'
    | 'reschedule'
    | 'swap'
    | 'substitute'
    | 'clear'
    | 'restore'
    | 'notify'
    | 'screen'
    | 'restart_app'
    | 'activate_cloud'
    | 'update_app'
    | 'install_plugin'
    | 'shutdown_system'
    | 'restart_system'
    | 'rename_device'
  ),
  ...(
    | 'view_details'
    | 'view_telemetry'
    | 'view_calendar'
    | 'view_operations'
    | 'view_receipts'
    | 'publish_profile'
    | 'publish_display'
    | 'publish_risky'
    | 'run_rule'
    | 'rollback'
    | 'reschedule'
    | 'swap'
    | 'substitute'
    | 'clear'
    | 'restore'
    | 'notify'
    | 'screen'
    | 'restart_app'
    | 'activate_cloud'
    | 'update_app'
    | 'install_plugin'
    | 'shutdown_system'
    | 'restart_system'
    | 'rename_device'
  )[]
]
export type FieldUsername1 = string
export type FieldDeviceId = string | null
export type FieldGroupId = string | null
/**
 * @minItems 1
 * @maxItems 24
 */
export type FieldPermissions1 = [
  (
    | 'view_details'
    | 'view_telemetry'
    | 'view_calendar'
    | 'view_operations'
    | 'view_receipts'
    | 'publish_profile'
    | 'publish_display'
    | 'publish_risky'
    | 'run_rule'
    | 'rollback'
    | 'reschedule'
    | 'swap'
    | 'substitute'
    | 'clear'
    | 'restore'
    | 'notify'
    | 'screen'
    | 'restart_app'
    | 'activate_cloud'
    | 'update_app'
    | 'install_plugin'
    | 'shutdown_system'
    | 'restart_system'
    | 'rename_device'
  ),
  ...(
    | 'view_details'
    | 'view_telemetry'
    | 'view_calendar'
    | 'view_operations'
    | 'view_receipts'
    | 'publish_profile'
    | 'publish_display'
    | 'publish_risky'
    | 'run_rule'
    | 'rollback'
    | 'reschedule'
    | 'swap'
    | 'substitute'
    | 'clear'
    | 'restore'
    | 'notify'
    | 'screen'
    | 'restart_app'
    | 'activate_cloud'
    | 'update_app'
    | 'install_plugin'
    | 'shutdown_system'
    | 'restart_system'
    | 'rename_device'
  )[]
]
export type FieldName = string
export type FieldName1 = string | null
export type FieldGroupId1 = string | null
export type FieldName2 = string
export type FieldGroupId2 = string | null
export type FieldName3 = string
export type FieldKind = 'profile' | 'display_config'
export type FieldKind1 = 'profile' | 'display_config'
export type FieldRevision = number
export type FieldName4 = string | null
export type FieldContent2 = {
  [k: string]: unknown
} | null
export type FieldArchived = boolean | null
export type FieldId = string
export type FieldRevision1 = number
export type FieldRulesMode = ('preserve' | 'replace' | 'clear') | null
/**
 * @minItems 1
 * @maxItems 2
 */
export type FieldResources = [ResourceRef, ...ResourceRef[]]
/**
 * @maxItems 1000
 */
export type FieldDeviceIds = string[]
/**
 * @maxItems 1000
 */
export type FieldGroupIds = string[]
export type FieldNote = string
export type FieldRegularProfile = boolean
/**
 * @maxItems 1000
 */
export type FieldDeviceIds1 = string[]
/**
 * @maxItems 1000
 */
export type FieldGroupIds1 = string[]
export type FieldNote1 = string
export type FieldRegularProfile1 = boolean
export type FieldCode = string
export type FieldClaimId = string
export type FieldDeviceSecret = string
export type FieldClientVersion = string
export type FieldGeneration = number
export type FieldVersionId = string | null
/**
 * @maxItems 10
 */
export type FieldProfile = number[]
/**
 * @maxItems 10
 */
export type FieldDisplayConfig = number[]
export type FieldClientVersion1 = string
export type FieldAssignmentId = string
export type FieldKind2 = 'profile' | 'display_config'
export type FieldGeneration1 = number
export type FieldVersionId1 = string
export type FieldAttempt = number
export type FieldResult = 'applied' | 'failed' | 'blocked'
export type FieldReason = string
export type FieldDate = string
export type FieldWeekId = string
export type FieldPeriod = number | null
export type FieldPluginId = string
export type FieldReleaseId = string
export type FieldAction =
  | 'reschedule'
  | 'clear'
  | 'swap'
  | 'substitute'
  | 'restore'
  | 'notify'
  | 'run_rule'
  | 'restart_app'
  | 'activate_cloud'
  | 'shutdown_system'
  | 'restart_system'
  | 'update_app'
  | 'install_plugin'
export type FieldRuleId = string | null
export type FieldSourceWeek = string
export type FieldSourceWeekday = number | null
export type FieldSubject = string
export type FieldMessage = string
export type FieldConfirmRisk = boolean
export type FieldRequestId = string
export type FieldPreviewToken = string
export type FieldId1 = string
export type FieldCommit = string
export type FieldType = string
export type FieldBuiltAt = string
export type FieldStarttime = string
export type FieldEndtime = string
export type FieldSubject1 = string
export type FieldDate1 = string
export type FieldSourceweekscheduleid = string
export type FieldSourceweekday = number
/**
 * @maxItems 1000
 */
export type FieldSourceclasses = Course[]
/**
 * @maxItems 1000
 */
export type FieldClasses = Course[]
export type FieldName5 = string
export type FieldEnableday = number
/**
 * @maxItems 1000
 */
export type FieldClasses1 = Course[]
export type FieldName6 = string
export type FieldPrimary = boolean
export type FieldVersion = 1
export type FieldName7 = string
export type FieldSemesterstartdate = string | null
export type FieldName8 = string
export type FieldSimplifiedname = string
export type FieldTeacher = string
/**
 * @maxItems 1000
 */
export type FieldSubjects = Subject[]
export type FieldName9 = string
export type FieldStarttime1 = string
export type FieldEndtime1 = string
/**
 * @maxItems 1000
 */
export type FieldTimepoints = TimeRange[]
/**
 * @maxItems 100
 */
export type FieldTimelines = TimeLine[]
export type FieldName10 = string
export type FieldId2 = string
export type FieldMode1 = 'all' | 'odd' | 'even'
/**
 * @maxItems 7
 */
export type FieldDayschedules = DaySchedule[]
/**
 * @maxItems 100
 */
export type FieldSchedules = WeekSchedule[]
export type FieldActiveweekscheduleid = string
/**
 * @maxItems 1000
 */
export type FieldDateoverrides = DateOverride[]
export type FieldId3 = string
export type FieldName11 = string
export type FieldEnabled = boolean
export type FieldText = string
/**
 * @minItems 1
 * @maxItems 7
 */
export type FieldWeekdays = [number, ...number[]]
export type FieldCourse = number
export type FieldSubject2 = string
export type FieldPeriod1 = number
export type FieldTiming = number
export type FieldTime = string
export type FieldOffsetminutes = number
/**
 * @maxItems 1000
 */
export type FieldReminderrules = ReminderRule[]
/**
 * @maxItems 1000
 */
export type FieldAutomationrules = ReminderRule[]
export type FieldId4 = string
export type FieldRunning = boolean
export type FieldBuildNumber = number
export type FieldAutomaticUpdates = boolean
export type FieldInstanceId = string
export type FieldRuleSession = string | null
/**
 * @maxItems 1000
 */
export type FieldRuleHashes = string[]
export type FieldProfileId = string
export type FieldTimezone = string
export type FieldUtcOffset = number
/**
 * @maxItems 64
 */
export type FieldMonitors = MonitorInfo[]
/**
 * @maxItems 256
 */
export type FieldPlugins = PluginState[]
export type FieldCloudProfileActive = boolean
export type FieldScreenPreview = boolean
export type FieldScreenFrames = boolean
export type FieldScreenSnapshots = boolean
export type FieldPowerControl = boolean
export type FieldBootId = string | null
export type FieldPluginInstallGrant = string | null
export type FieldRemoteReminders = boolean | null
export type FieldStatus =
  'running' | 'blocked' | 'applied' | 'conflict' | 'expired' | 'failed' | 'accepted' | 'updating' | 'up_to_date'
export type FieldReason1 = string
export type FieldBootId1 = string | null
export type FieldTargetBuild = number | null
export type FieldGrant = string
export type FieldMonitor = string
export type FieldReason2 = 'desktop_unavailable' | 'monitor_unavailable' | 'capture_failed' | 'upload_failed'
export type FieldSoundenabled = boolean
export type FieldSound = 'bell' | 'soft' | 'double'
export type FieldSoundvolume = number
export type FieldTtsenabled = boolean
export type FieldTtsvolume = number
export type FieldEdgeenabled = boolean
export type FieldEdgevoice =
  'zh-CN-XiaoxiaoNeural' | 'zh-CN-XiaoyiNeural' | 'zh-CN-YunxiNeural' | 'zh-CN-YunjianNeural' | 'zh-CN-YunyangNeural'
export type FieldVoice = string
export type FieldRate = number
export type FieldPitch = number
export type FieldDisplayMode = 'course_bar' | 'tray' | 'both' | 'fullscreen'
export type FieldDurationSeconds = number
/**
 * @maxItems 1000
 */
export type FieldDeviceIds2 = string[]
/**
 * @maxItems 1000
 */
export type FieldGroupIds2 = string[]
export type FieldTimezone1 = string
export type FieldUtcOffset1 = number | null
export type FieldScheduledAt = string | null
export type FieldTimeOfDay = string | null
export type FieldWeekdays1 = [number, ...number[]] | null
export type FieldEndDate = string | null
export type FieldTitle = string
export type FieldMessage1 = string
export type FieldTtsText = string
export type FieldTtlMinutes = number
export type FieldSendMode = 'immediate' | 'once' | 'recurring'
/**
 * @maxItems 1000
 */
export type FieldDeviceIds3 = string[]
/**
 * @maxItems 1000
 */
export type FieldGroupIds3 = string[]
export type FieldRequestId1 = string
export type FieldPreviewToken1 = string
export type FieldEnabled1 = boolean | null
export type FieldTitle1 = string | null
export type FieldMessage2 = string | null
export type FieldTtsText1 = string | null
export type FieldTtlMinutes1 = number | null
export type FieldAudioSupported = boolean
export type FieldTtsSupported = boolean
export type FieldEdgeTtsSupported = boolean
export type FieldStatus1 = 'applied' | 'failed' | 'expired'
export type FieldReason3 = string
export type FieldRepository = string
export type FieldReason4 = string
export type FieldThemecolor = string
export type FieldThememode = 'system' | 'light' | 'dark'
export type FieldWindoweffect = 'normal' | 'elaMica' | 'mica' | 'micaAlt' | 'acrylic' | 'dwmBlur'
export type FieldTypeid = ('builtin/date' | 'builtin/courseView' | 'builtin/countdown' | 'builtin/textTip') | string
export type FieldInstanceid = string
export type FieldEnabled2 = boolean
export type FieldText1 = string | null
export type FieldCoursespacing = number | null
export type FieldEnable = boolean
export type FieldTargetdatetime = string
export type FieldLabeltag = string
export type FieldEnglishtag = string
export type FieldShowmilliseconds = boolean
export type FieldUselegacyplacement = boolean
export type FieldRightmargin = number
export type FieldBottommargin = number
export type FieldScalepercent = number
export type FieldEnable1 = boolean
export type FieldHeight = number
export type FieldComponentspacing = number
/**
 * @maxItems 32
 */
export type FieldComponents = Component[]
export type FieldEnabled3 = boolean
export type FieldSoundvolume1 = number
export type FieldTtsvolume1 = number
export type FieldVoice1 = string
export type FieldEdgeenabled1 = boolean
export type FieldEdgevoice1 =
  'zh-CN-XiaoxiaoNeural' | 'zh-CN-XiaoyiNeural' | 'zh-CN-YunxiNeural' | 'zh-CN-YunjianNeural' | 'zh-CN-YunyangNeural'
export type FieldRate1 = number
export type FieldPitch1 = number
export type FieldSoundenabled1 = boolean
export type FieldSound1 = 'bell' | 'soft' | 'double'
export type FieldTtsenabled1 = boolean
export type FieldTtstext = string
export type FieldEnable2 = boolean
export type FieldClassstarted = boolean
export type FieldClassended = boolean
export type FieldStartingsoon = boolean
export type FieldAdvanceminutes = number
export type FieldStartedtext = string
export type FieldEndedtext = string
export type FieldSoontext = string
export type FieldExepath = string
export type FieldClassname = string
export type FieldTitlecontains = string
export type FieldEnabled4 = boolean
/**
 * @maxItems 256
 */
export type FieldRules = WindowInterceptionRule[]
export type FieldSchemaVersion = 1 | 2 | 4 | 5 | 6
export type FieldAutomaticupdates = boolean
export type FieldId5 = string
export type FieldUsername2 = string
export type FieldCreatedAt = string
export type FieldCanManagePlugins = boolean
export type FieldId6 = string
export type FieldDeviceId1 = string | null
export type FieldGroupId3 = string | null
export type FieldTargetName = string
export type FieldOwnerUsername = string
export type FieldRecipientUsername = string
export type FieldPermissions2 = (
  | 'view_details'
  | 'view_telemetry'
  | 'view_calendar'
  | 'view_operations'
  | 'view_receipts'
  | 'publish_profile'
  | 'publish_display'
  | 'publish_risky'
  | 'run_rule'
  | 'rollback'
  | 'reschedule'
  | 'swap'
  | 'substitute'
  | 'clear'
  | 'restore'
  | 'notify'
  | 'screen'
  | 'restart_app'
  | 'activate_cloud'
  | 'update_app'
  | 'install_plugin'
  | 'shutdown_system'
  | 'restart_system'
  | 'rename_device'
)[]
export type FieldStatus2 = 'pending' | 'accepted'
export type FieldCreatedAt1 = string
export type FieldUpdatedAt = string
export type FieldAcceptedAt = string | null
export type FieldIsOwner = boolean
export type FieldOwnerUsername1 = string
export type FieldPermissions3 = (
  | 'view_details'
  | 'view_telemetry'
  | 'view_calendar'
  | 'view_operations'
  | 'view_receipts'
  | 'publish_profile'
  | 'publish_display'
  | 'publish_risky'
  | 'run_rule'
  | 'rollback'
  | 'reschedule'
  | 'swap'
  | 'substitute'
  | 'clear'
  | 'restore'
  | 'notify'
  | 'screen'
  | 'restart_app'
  | 'activate_cloud'
  | 'update_app'
  | 'install_plugin'
  | 'shutdown_system'
  | 'restart_system'
  | 'rename_device'
)[]
export type FieldShareSources = ('device' | 'group')[]
export type FieldShareCount = number
export type FieldId7 = string
export type FieldName12 = string
export type FieldCreatedAt2 = string
export type FieldKind3 = 'profile' | 'display_config'
export type FieldGeneration2 = number
export type FieldAssignmentId1 = string | null
export type FieldTargetVersionId = string | null
export type FieldAppliedVersionId = string | null
export type FieldAppliedGeneration = number
export type FieldAttempt1 = number
export type FieldStatus3 = 'pending' | 'applied' | 'failed' | 'blocked'
export type FieldReason5 = string
export type FieldId8 = string
export type FieldAssignmentId2 = string
export type FieldKind4 = 'profile' | 'display_config'
export type FieldGeneration3 = number
export type FieldVersionId2 = string
export type FieldAttempt2 = number
export type FieldResult1 = 'applied' | 'failed' | 'blocked'
export type FieldReason6 = string
export type FieldCreatedAt3 = string
export type FieldPublisher = string
export type FieldCreatedAt4 = string
export type FieldKind5 = 'profile' | 'display_config'
export type FieldGeneration4 = number
export type FieldStatus4 = string
export type FieldIsOwner1 = boolean
export type FieldOwnerUsername2 = string
export type FieldPermissions4 = (
  | 'view_details'
  | 'view_telemetry'
  | 'view_calendar'
  | 'view_operations'
  | 'view_receipts'
  | 'publish_profile'
  | 'publish_display'
  | 'publish_risky'
  | 'run_rule'
  | 'rollback'
  | 'reschedule'
  | 'swap'
  | 'substitute'
  | 'clear'
  | 'restore'
  | 'notify'
  | 'screen'
  | 'restart_app'
  | 'activate_cloud'
  | 'update_app'
  | 'install_plugin'
  | 'shutdown_system'
  | 'restart_system'
  | 'rename_device'
)[]
export type FieldShareSources1 = ('device' | 'group')[]
export type FieldShareCount1 = number
export type FieldPublications = DevicePublication[] | null
export type FieldId9 = string
export type FieldName13 = string
export type FieldGroupId4 = string | null
export type FieldCreatedAt5 = string
export type FieldRevokedAt = string | null
export type FieldLastSeenAt = string | null
export type FieldClientVersion2 = string
export type FieldOnline = boolean
export type FieldChannels = ChannelView[]
export type FieldReceipts = ReceiptView[] | null
export type FieldId10 = string
export type FieldName14 = string
export type FieldKind6 = 'profile' | 'display_config'
export type FieldRevision2 = number
export type FieldArchived1 = boolean
export type FieldCreatedAt6 = string
export type FieldUpdatedAt1 = string
export type FieldContent3 = {
  [k: string]: unknown
} | null
export type FieldRequiresUpdatePermission = boolean
export type FieldId11 = string
export type FieldResourceId = string
export type FieldKind7 = 'profile' | 'display_config'
export type FieldSha256 = string
export type FieldFormatVersion = number
export type FieldAssignmentId3 = string
export type FieldDeviceId2 = string
export type FieldDeviceName = string
export type FieldKind8 = 'profile' | 'display_config'
export type FieldGeneration5 = number
export type FieldVersionId3 = string
export type FieldSuperseded = boolean
export type FieldStatus5 = 'pending' | 'applied' | 'failed' | 'blocked'
export type FieldReason7 = string
export type FieldId12 = string
export type FieldCreatedAt7 = string
export type FieldNote2 = string
export type FieldRollbackOf = string | null
export type FieldVersions = VersionView[]
export type FieldTargetCount = number
export type FieldTargets = TargetView[] | null
export type FieldKind9 = 'profile' | 'display_config'
export type FieldGeneration6 = number
export type FieldAssignmentId4 = string | null
export type FieldTargetVersionId1 = string | null
export type FieldAppliedVersionId1 = string | null
export type FieldAppliedGeneration1 = number
export type FieldAttempt3 = number
export type FieldStatus6 = 'pending' | 'applied' | 'failed' | 'blocked'
export type FieldReason8 = string
export type FieldVersionId4 = string
export type FieldSha2561 = string
export type FieldFormatVersion1 = number
export type FieldCompatible = boolean
export type FieldDownloadUrl = string | null
export type FieldDeviceId3 = string
export type FieldServerTime = string
export type FieldSyncAfterSeconds = number
export type FieldQtPower = boolean
export type FieldQtScreenSnapshots = boolean
export type FieldQtUpdate = boolean
export type FieldQtPluginInstall = boolean
export type FieldQtRemoteReminders = boolean
export type FieldId13 = string
export type FieldName15 = string
export type FieldReason9 = 'unknown_capabilities' | 'unsupported_format'
export type FieldId14 = string
export type FieldName16 = string
export type FieldKind10 = 'profile' | 'display_config'
export type FieldSha2562 = string
export type FieldRule = string
export type FieldActions = string[]
export type FieldRisks = RuleRisk[]
export type FieldPreviewToken2 = string
export type FieldDevices = PreviewDevice[]
export type FieldVersions1 = PreviewVersion[]
export type FieldExcluded = ExcludedDevice[]
export type FieldCsrfToken = string
export type FieldWarnings = string[]
export type FieldReceiptId = string
export type FieldDuplicate = boolean
export type FieldId15 = string
export type FieldName17 = string
export type FieldGroupId5 = string | null
export type FieldExpiresAt = string
export type FieldRevokedAt1 = string | null
export type FieldDeviceId4 = string | null
export type FieldTargetDeviceId = string | null
export type FieldCreatedAt8 = string
export type FieldCode1 = string | null
export type FieldDeviceId5 = string
export type FieldName18 = string
export type FieldCsrfToken1 = string
export type FieldAuthenticated = boolean
export type FieldId16 = string
export type FieldImage = string
export type FieldExpiresAt1 = string
export type FieldWarnings1 = string[]
export type FieldSpecial = boolean | null
export type FieldScheduleId = string | null
export type FieldName19 = string | null
export type FieldError = string | null
export type FieldMatches = string[] | null
export type FieldClasses2 = {
  [k: string]: unknown
}[]
export type FieldStatus7 = 'ok' | 'ready'
export type FieldCode2 = string
export type FieldMessage3 = string
export type FieldDetails =
  | {
      [k: string]: unknown
    }
  | unknown[]
  | string
  | null
export type FieldRequestId2 = string
export type FieldItems = {
  [k: string]: unknown
}[]
export type FieldTotal = number
export type FieldPage = number
export type FieldPageSize = number
export type FieldId17 = string
export type FieldAction1 =
  | 'reschedule'
  | 'clear'
  | 'swap'
  | 'substitute'
  | 'restore'
  | 'notify'
  | 'run_rule'
  | 'restart_app'
  | 'activate_cloud'
  | 'shutdown_system'
  | 'restart_system'
  | 'update_app'
  | 'install_plugin'
export type FieldStatus8 =
  | 'pending'
  | 'blocked'
  | 'applied'
  | 'conflict'
  | 'expired'
  | 'failed'
  | 'accepted'
  | 'restarting'
  | 'updating'
  | 'up_to_date'
  | 'running'
export type FieldReason10 = string
export type FieldDates = string[]
export type FieldCreatedAt9 = string
export type FieldUpdatedAt2 = string
export type FieldTargetBuild1 = number | null
export type FieldInstalledBuild = number | null
export type FieldVersion1 = string
export type FieldSize = number
export type FieldSha2563 = string
export type FieldDownloadPath = string
export type FieldPublishedAt = string
export type FieldId18 = string
export type FieldPackageVersion = string
export type FieldId19 = string
export type FieldName20 = string
export type FieldRisks1 = string[]
export type FieldRules1 = RuleInfo[]
export type FieldReportedAt = string | null
export type FieldOperations = OperationView[]
export type FieldPowerAvailable = boolean
export type FieldScreenAvailable = boolean
export type FieldUpdateAvailable = boolean
export type FieldPluginInstallAvailable = boolean
export type FieldSpecial1 = boolean
export type FieldSourceId = string
export type FieldSourceWeekday1 = number
export type FieldSourceClasses = Course[]
export type FieldClasses3 = Course[]
export type FieldError1 = boolean
export type FieldDate2 = string
export type FieldWeekId1 = string
export type FieldPreviewToken3 = string
export type FieldProfileId1 = string
export type FieldChanges = DateChange[]
export type FieldId20 = string
export type FieldAction2 =
  | 'reschedule'
  | 'clear'
  | 'swap'
  | 'substitute'
  | 'restore'
  | 'notify'
  | 'run_rule'
  | 'restart_app'
  | 'activate_cloud'
  | 'shutdown_system'
  | 'restart_system'
  | 'update_app'
  | 'install_plugin'
export type FieldStatus9 =
  | 'pending'
  | 'blocked'
  | 'applied'
  | 'conflict'
  | 'expired'
  | 'failed'
  | 'accepted'
  | 'restarting'
  | 'updating'
  | 'up_to_date'
  | 'running'
export type FieldReason11 = string
export type FieldDates1 = string[]
export type FieldCreatedAt10 = string
export type FieldUpdatedAt3 = string
export type FieldTargetBuild2 = number | null
export type FieldInstalledBuild1 = number | null
export type FieldRuleHash = string | null
export type FieldRuleSession1 = string | null
export type FieldProfileId2 = string
export type FieldChanges1 = DateChange[]
export type FieldExpiresAt2 = string
export type FieldScreenEnabled = boolean
export type FieldId21 = string
export type FieldMonitor1 = string
export type FieldClosed = boolean
export type FieldReason12 = string
export type FieldId22 = string
export type FieldMonitor2 = string
export type FieldDeviceId6 = string
export type FieldDeviceName1 = string
export type FieldOnline1 = boolean
export type FieldRemoteRemindersSupported = boolean
export type FieldCustomized = boolean
export type FieldUpdatedAt4 = string | null
export type FieldUpdatedCount = number
export type FieldDeviceIds4 = string[]
export type FieldTitle2 = string
export type FieldMessage4 = string
export type FieldTtsText2 = string
export type FieldTtlMinutes2 = number
export type FieldSendMode1 = 'immediate' | 'once' | 'recurring'
export type FieldTimezone2 = string
export type FieldUtcOffset2 = number | null
export type FieldTimeOfDay1 = string
export type FieldWeekdays2 = number[]
export type FieldDeviceIds5 = string[]
export type FieldGroupIds4 = string[]
export type FieldId23 = string
export type FieldName21 = string
export type FieldOnline2 = boolean
export type FieldLegacyReady = boolean
export type FieldReason13 = string
export type FieldId24 = string
export type FieldName22 = string
export type FieldOnline3 = boolean
export type FieldPreviewToken4 = string
export type FieldSendMode2 = 'immediate' | 'once' | 'recurring'
export type FieldAvailableAt = string
export type FieldExpiresAt3 = string | null
export type FieldDevices1 = PreviewRichDevice[]
export type FieldDowngraded = PreviewDowngradedDevice[]
export type FieldPending = number
export type FieldDelivered = number
export type FieldApplied1 = number
export type FieldExpired = number
export type FieldFailed = number
export type FieldCanceled = number
export type FieldId25 = string
export type FieldDeviceId7 = string
export type FieldDeviceName2 = string
export type FieldMode2 = 'rich' | 'legacy'
export type FieldStatus10 = 'pending' | 'delivered' | 'applied' | 'expired' | 'failed' | 'canceled'
export type FieldReason14 = string
export type FieldOperationId = string | null
export type FieldDispatchedAt = string | null
export type FieldUpdatedAt5 = string
export type FieldId26 = string
export type FieldScheduleId1 = string | null
export type FieldSendMode3 = 'immediate' | 'once' | 'recurring'
export type FieldTitle3 = string
export type FieldMessage5 = string
export type FieldTtsText3 = string
export type FieldAvailableAt1 = string
export type FieldExpiresAt4 = string
export type FieldCreatedAt11 = string
export type FieldDeliveries = RemoteReminderDeliveryView[] | null
export type FieldId27 = string
export type FieldCanceledCount = number
export type FieldId28 = string
export type FieldTitle4 = string
export type FieldMessage6 = string
export type FieldTtsText4 = string
export type FieldTtlMinutes3 = number
export type FieldTargetDeviceIds = string[]
export type FieldTargetCount1 = number
export type FieldTimezone3 = string
export type FieldTimeOfDay2 = string
export type FieldWeekdays3 = number[]
export type FieldEndDate1 = string | null
export type FieldEnabled5 = boolean
export type FieldNextRunAt = string | null
export type FieldLastRunAt = string | null
export type FieldCreatedAt12 = string
export type FieldUpdatedAt6 = string
export type FieldDeliveryId = string
export type FieldReminderId = string
export type FieldTitle5 = string
export type FieldMessage7 = string
export type FieldTtsText5 = string
export type FieldDisplayMode1 = 'course_bar' | 'tray' | 'both' | 'fullscreen'
export type FieldDurationSeconds1 = number
export type FieldExpiresAt5 = string
export type FieldPollAfterSeconds = number
export type FieldId29 = string
export type FieldStatus11 = 'pending' | 'delivered' | 'applied' | 'expired' | 'failed' | 'canceled'
export type FieldReason15 = string
export type FieldUpdatedAt7 = string
export type FieldPluginId1 = string
export type FieldName23 = string
export type FieldVersion2 = string
export type FieldReleaseVersion = string
export type FieldAuthor = string
export type FieldDescription = string
export type FieldIcon = string | null
export type FieldIconPath = string | null
export type FieldItems1 = PluginMarketListing[]
export type FieldTotal1 = number
export type FieldPage1 = number
export type FieldPageSize1 = number
export type FieldId30 = string
export type FieldName24 = string
export type FieldPreviewText = string
export type FieldVersion3 = string
export type FieldSize1 = number
export type FieldSha2564 = string
export type FieldDownloadPath1 = string
export type FieldPublishedAt1 = string
export type FieldVersion4 = string
export type FieldSize2 = number
export type FieldSha2565 = string
export type FieldDownloadPath2 = string
export type FieldPublishedAt2 = string
export type FieldId31 = string
export type FieldPackageVersion1 = string
export type FieldCourseBarComponents = MarketComponent[] | null
export type FieldPluginId2 = string
export type FieldName25 = string
export type FieldVersion5 = string
export type FieldReleaseVersion1 = string
export type FieldAuthor1 = string
export type FieldDescription1 = string
export type FieldIcon1 = string | null
export type FieldIconPath1 = string | null
export type FieldManifestVersion = 3
export type FieldApiVersion = 2
export type FieldVersions2 = PluginMarketDownload[]
export type FieldReleases = PluginMarketReleaseDownload[]
export type FieldId32 = string
export type FieldRepository1 = string
export type FieldTag = string
export type FieldAsset = string
export type FieldPluginId3 = string
export type FieldVersion6 = string
export type FieldName26 = string
export type FieldIcon2 = string | null
export type FieldIconPath2 = string | null
export type FieldStatus12 = 'approved' | 'withdrawn'
export type FieldReason16 = string | null
export type FieldReleaseUrl = string
export type FieldSha2566 = string
export type FieldCreatedAt13 = string
export type FieldOwnerUsername3 = string | null
export type FieldItems2 = PluginMarketSubmissionView[]
export type FieldTotal2 = number
export type FieldPage2 = number
export type FieldPageSize2 = number

export interface WireContracts {
  Credentials?: Credentials
  ConsoleAppearance?: ConsoleAppearance
  PasswordChange?: PasswordChange
  ShareInvite?: ShareInvite
  ShareEdit?: ShareEdit
  Named?: Named
  DeviceEdit?: DeviceEdit
  PairCodeCreate?: PairCodeCreate
  ResourceCreate?: ResourceCreate
  ResourceValidate?: ResourceValidate
  ResourceEdit?: ResourceEdit
  ResourceRef?: ResourceRef
  ReleaseRequest?: ReleaseRequest
  RollbackRequest?: RollbackRequest
  PairClaim?: PairClaim
  LocalState?: LocalState
  SupportedFormats?: SupportedFormats
  SyncRequest?: SyncRequest
  ReceiptRequest?: ReceiptRequest
  DatePoint?: DatePoint
  PluginInstall?: PluginInstall
  OperationRequest?: OperationRequest
  SaveOperation?: SaveOperation
  BuildInfo?: BuildInfo
  Course?: Course
  DateOverride?: DateOverride
  DaySchedule?: DaySchedule
  MonitorInfo?: MonitorInfo
  NativeProfile?: NativeProfile
  PluginState?: PluginState
  Profile?: Profile
  ReminderRule?: ReminderRule
  SoftwareUpdateTelemetry?: SoftwareUpdateTelemetry
  Subject?: Subject
  TimeLine?: TimeLine
  TimeRange?: TimeRange
  WeekSchedule?: WeekSchedule
  Telemetry?: Telemetry
  OperationResult?: OperationResult
  PluginInstallAuthorization?: PluginInstallAuthorization
  ScreenOpen?: ScreenOpen
  ScreenDeviceStop?: ScreenDeviceStop
  DeviceReminderAudio?: DeviceReminderAudio
  DeviceReminderConfig?: DeviceReminderConfig
  DeviceReminderSettingsApply?: DeviceReminderSettingsApply
  ScheduleSpec?: ScheduleSpec
  RemoteReminderRequest?: RemoteReminderRequest
  RemoteReminderSend?: RemoteReminderSend
  RemoteReminderScheduleEdit?: RemoteReminderScheduleEdit
  RemoteReminderPollRequest?: RemoteReminderPollRequest
  RemoteReminderResult?: RemoteReminderResult
  PluginMarketSubmit?: PluginMarketSubmit
  PluginMarketUnlist?: PluginMarketUnlist
  Appearance?: Appearance
  Component?: Component
  Countdown?: Countdown
  CourseBar?: CourseBar
  PluginPreference?: PluginPreference
  PluginPreferences?: PluginPreferences
  ReminderAudio?: ReminderAudio
  ReminderConfig?: ReminderConfig
  ReminderSound?: ReminderSound
  WindowInterception?: WindowInterception
  WindowInterceptionRule?: WindowInterceptionRule
  DisplayConfig?: DisplayConfig
  AccountView?: AccountView
  ShareView?: ShareView
  GroupView?: GroupView
  ChannelView?: ChannelView
  ReceiptView?: ReceiptView
  DevicePublication?: DevicePublication
  DeviceView?: DeviceView
  ResourceView?: ResourceView
  VersionView?: VersionView
  TargetView?: TargetView
  ReleaseView?: ReleaseView
  SyncTarget?: SyncTarget
  SyncView?: SyncView
  ExcludedDevice?: ExcludedDevice
  PreviewDevice?: PreviewDevice
  PreviewVersion?: PreviewVersion
  RuleRisk?: RuleRisk
  PreviewView?: PreviewView
  LoginView?: LoginView
  ResourceSaveView?: ResourceSaveView
  ReceiptSavedView?: ReceiptSavedView
  PairingView?: PairingView
  PairResult?: PairResult
  CSRFView?: CSRFView
  CaptchaView?: CaptchaView
  ValidationView?: ValidationView
  DatePreviewView?: DatePreviewView
  HealthView?: HealthView
  ErrorDetail?: ErrorDetail
  ErrorView?: ErrorView
  Paged?: Paged
  OperationView?: OperationView
  PluginInstallPackage?: PluginInstallPackage
  RuleInfo?: RuleInfo
  DeviceOperationsView?: DeviceOperationsView
  CalendarDay?: CalendarDay
  DateChange?: DateChange
  OperationPreview?: OperationPreview
  DeviceTask?: DeviceTask
  TaskPollView?: TaskPollView
  ScreenView?: ScreenView
  ScreenTarget?: ScreenTarget
  ScreenPollView?: ScreenPollView
  DeviceReminderSettingsView?: DeviceReminderSettingsView
  DeviceReminderSettingsApplyView?: DeviceReminderSettingsApplyView
  RemoteReminderPreferences?: RemoteReminderPreferences
  RemoteReminderPreferencesView?: RemoteReminderPreferencesView
  PreviewDowngradedDevice?: PreviewDowngradedDevice
  PreviewRichDevice?: PreviewRichDevice
  RemoteReminderPreview?: RemoteReminderPreview
  DeliveryCounts?: DeliveryCounts
  RemoteReminderDeliveryView?: RemoteReminderDeliveryView
  RemoteReminderView?: RemoteReminderView
  RemoteReminderCancelView?: RemoteReminderCancelView
  RemoteReminderScheduleView?: RemoteReminderScheduleView
  DeviceRemoteReminderPayload?: DeviceRemoteReminderPayload
  RemoteReminderPollView?: RemoteReminderPollView
  RemoteReminderResultView?: RemoteReminderResultView
  PluginMarketListing?: PluginMarketListing
  PluginMarketCatalogView?: PluginMarketCatalogView
  MarketComponent?: MarketComponent
  PluginMarketDownload?: PluginMarketDownload
  PluginMarketReleaseDownload?: PluginMarketReleaseDownload
  PluginMarketDetail?: PluginMarketDetail
  PluginMarketSubmissionView?: PluginMarketSubmissionView
  PluginMarketSubmissionsView?: PluginMarketSubmissionsView
}
export interface Credentials {
  username: FieldUsername
  password: FieldPassword
  captcha_id?: FieldCaptchaId
  captcha_answer?: FieldCaptchaAnswer
}
export interface ConsoleAppearance {
  color: FieldColor
  mode: FieldMode
}
export interface PasswordChange {
  old_password: FieldOldPassword
  new_password: FieldNewPassword
}
export interface ShareInvite {
  permissions: FieldPermissions
  username: FieldUsername1
  device_id?: FieldDeviceId
  group_id?: FieldGroupId
}
export interface ShareEdit {
  permissions: FieldPermissions1
}
export interface Named {
  name: FieldName
}
export interface DeviceEdit {
  name?: FieldName1
  group_id?: FieldGroupId1
}
export interface PairCodeCreate {
  name: FieldName2
  group_id?: FieldGroupId2
}
export interface ResourceCreate {
  name: FieldName3
  kind: FieldKind
  content: FieldContent
}
export interface FieldContent {
  [k: string]: unknown
}
export interface ResourceValidate {
  kind: FieldKind1
  content: FieldContent1
}
export interface FieldContent1 {
  [k: string]: unknown
}
export interface ResourceEdit {
  revision: FieldRevision
  name?: FieldName4
  content?: FieldContent2
  archived?: FieldArchived
}
export interface ResourceRef {
  id: FieldId
  revision: FieldRevision1
}
export interface ReleaseRequest {
  rules_mode?: FieldRulesMode
  resources: FieldResources
  device_ids?: FieldDeviceIds
  group_ids?: FieldGroupIds
  note?: FieldNote
  regular_profile?: FieldRegularProfile
}
export interface RollbackRequest {
  device_ids?: FieldDeviceIds1
  group_ids?: FieldGroupIds1
  note?: FieldNote1
  regular_profile?: FieldRegularProfile1
}
export interface PairClaim {
  code: FieldCode
  claim_id: FieldClaimId
  device_secret: FieldDeviceSecret
  client_version?: FieldClientVersion
}
export interface LocalState {
  generation: FieldGeneration
  version_id?: FieldVersionId
}
export interface SupportedFormats {
  profile?: FieldProfile
  display_config?: FieldDisplayConfig
}
export interface SyncRequest {
  client_version?: FieldClientVersion1
  supported_formats?: SupportedFormats
  applied?: FieldApplied
}
export interface FieldApplied {
  [k: string]: LocalState
}
export interface ReceiptRequest {
  assignment_id: FieldAssignmentId
  kind: FieldKind2
  generation: FieldGeneration1
  version_id: FieldVersionId1
  attempt: FieldAttempt
  result: FieldResult
  reason?: FieldReason
}
export interface DatePoint {
  date: FieldDate
  week_id?: FieldWeekId
  period?: FieldPeriod
}
export interface PluginInstall {
  plugin_id: FieldPluginId
  release_id: FieldReleaseId
}
export interface OperationRequest {
  action: FieldAction
  rule_id?: FieldRuleId
  first?: DatePoint | null
  second?: DatePoint | null
  source_week?: FieldSourceWeek
  source_weekday?: FieldSourceWeekday
  subject?: FieldSubject
  message?: FieldMessage
  plugin?: PluginInstall | null
}
export interface SaveOperation {
  confirm_risk?: FieldConfirmRisk
  request_id: FieldRequestId
  preview_token: FieldPreviewToken
  operation: OperationRequest
}
export interface BuildInfo {
  id?: FieldId1
  commit?: FieldCommit
  type?: FieldType
  built_at?: FieldBuiltAt
}
export interface Course {
  startTime: FieldStarttime
  endTime: FieldEndtime
  subject: FieldSubject1
}
export interface DateOverride {
  date: FieldDate1
  sourceWeekScheduleId: FieldSourceweekscheduleid
  sourceWeekday: FieldSourceweekday
  sourceClasses: FieldSourceclasses
  classes: FieldClasses
}
export interface DaySchedule {
  name: FieldName5
  enableDay: FieldEnableday
  classes: FieldClasses1
}
export interface MonitorInfo {
  name: FieldName6
  primary?: FieldPrimary
}
export interface NativeProfile {
  version: FieldVersion
  profile: Profile
}
export interface Profile {
  name: FieldName7
  semesterStartDate?: FieldSemesterstartdate
  subjects: FieldSubjects
  timeLines: FieldTimelines
  schedules: FieldSchedules
  activeWeekScheduleId?: FieldActiveweekscheduleid
  dateOverrides?: FieldDateoverrides
  reminderRules?: FieldReminderrules
  automationRules?: FieldAutomationrules
}
export interface Subject {
  name: FieldName8
  simplifiedName: FieldSimplifiedname
  teacher: FieldTeacher
}
export interface TimeLine {
  name: FieldName9
  timePoints: FieldTimepoints
}
export interface TimeRange {
  startTime: FieldStarttime1
  endTime: FieldEndtime1
}
export interface WeekSchedule {
  name: FieldName10
  id: FieldId2
  mode: FieldMode1
  daySchedules: FieldDayschedules
}
export interface ReminderRule {
  id: FieldId3
  name: FieldName11
  enabled: FieldEnabled
  text: FieldText
  automation?: FieldAutomation
  weekdays: FieldWeekdays
  course: FieldCourse
  subject: FieldSubject2
  period: FieldPeriod1
  timing: FieldTiming
  time: FieldTime
  offsetMinutes: FieldOffsetminutes
}
export interface FieldAutomation {
  [k: string]: unknown
}
export interface PluginState {
  id: FieldId4
  running: FieldRunning
}
export interface SoftwareUpdateTelemetry {
  build_number: FieldBuildNumber
  automatic_updates: FieldAutomaticUpdates
  instance_id: FieldInstanceId
}
export interface Telemetry {
  rule_session?: FieldRuleSession
  rule_hashes?: FieldRuleHashes
  build?: BuildInfo
  profile_id?: FieldProfileId
  calendar?: NativeProfile | null
  timezone?: FieldTimezone
  utc_offset?: FieldUtcOffset
  monitors?: FieldMonitors
  plugins?: FieldPlugins
  cloud_profile_active?: FieldCloudProfileActive
  screen_preview?: FieldScreenPreview
  screen_frames?: FieldScreenFrames
  screen_snapshots?: FieldScreenSnapshots
  power_control?: FieldPowerControl
  boot_id?: FieldBootId
  software_update?: SoftwareUpdateTelemetry | null
  plugin_install_grant?: FieldPluginInstallGrant
  remote_reminders?: FieldRemoteReminders
}
export interface OperationResult {
  status: FieldStatus
  reason?: FieldReason1
  boot_id?: FieldBootId1
  target_build?: FieldTargetBuild
}
export interface PluginInstallAuthorization {
  grant: FieldGrant
}
export interface ScreenOpen {
  monitor: FieldMonitor
}
export interface ScreenDeviceStop {
  reason: FieldReason2
}
export interface DeviceReminderAudio {
  soundEnabled?: FieldSoundenabled
  sound?: FieldSound
  soundVolume?: FieldSoundvolume
  ttsEnabled?: FieldTtsenabled
  ttsVolume?: FieldTtsvolume
  edgeEnabled?: FieldEdgeenabled
  edgeVoice?: FieldEdgevoice
  voice?: FieldVoice
  rate?: FieldRate
  pitch?: FieldPitch
}
export interface DeviceReminderConfig {
  display_mode?: FieldDisplayMode
  duration_seconds?: FieldDurationSeconds
  audio?: DeviceReminderAudio
}
export interface DeviceReminderSettingsApply {
  config: DeviceReminderConfig
  device_ids?: FieldDeviceIds2
  group_ids?: FieldGroupIds2
}
export interface ScheduleSpec {
  timezone?: FieldTimezone1
  utc_offset?: FieldUtcOffset1
  scheduled_at?: FieldScheduledAt
  time_of_day?: FieldTimeOfDay
  weekdays?: FieldWeekdays1
  end_date?: FieldEndDate
}
export interface RemoteReminderRequest {
  title?: FieldTitle
  message: FieldMessage1
  tts_text?: FieldTtsText
  ttl_minutes?: FieldTtlMinutes
  send_mode?: FieldSendMode
  schedule?: ScheduleSpec | null
  device_ids?: FieldDeviceIds3
  group_ids?: FieldGroupIds3
}
export interface RemoteReminderSend {
  request_id: FieldRequestId1
  preview_token: FieldPreviewToken1
  reminder: RemoteReminderRequest
}
export interface RemoteReminderScheduleEdit {
  enabled?: FieldEnabled1
  title?: FieldTitle1
  message?: FieldMessage2
  tts_text?: FieldTtsText1
  ttl_minutes?: FieldTtlMinutes1
  schedule?: ScheduleSpec | null
}
export interface RemoteReminderPollRequest {
  audio_supported?: FieldAudioSupported
  tts_supported?: FieldTtsSupported
  edge_tts_supported?: FieldEdgeTtsSupported
}
export interface RemoteReminderResult {
  status: FieldStatus1
  reason?: FieldReason3
}
export interface PluginMarketSubmit {
  repository: FieldRepository
}
export interface PluginMarketUnlist {
  reason?: FieldReason4
}
export interface Appearance {
  themeColor?: FieldThemecolor
  themeMode?: FieldThememode
  windowEffect?: FieldWindoweffect
}
export interface Component {
  typeId: FieldTypeid
  instanceId: FieldInstanceid
  enabled?: FieldEnabled2
  settings?: FieldSettings
  text?: FieldText1
  courseSpacing?: FieldCoursespacing
}
export interface FieldSettings {
  [k: string]: unknown
}
export interface Countdown {
  enable?: FieldEnable
  targetDateTime?: FieldTargetdatetime
  labelTag?: FieldLabeltag
  englishTag?: FieldEnglishtag
  showMilliseconds?: FieldShowmilliseconds
  useLegacyPlacement?: FieldUselegacyplacement
  rightMargin?: FieldRightmargin
  bottomMargin?: FieldBottommargin
  scalePercent?: FieldScalepercent
}
export interface CourseBar {
  enable?: FieldEnable1
  height?: FieldHeight
  componentSpacing?: FieldComponentspacing
  components: FieldComponents
}
export interface PluginPreference {
  enabled: FieldEnabled3
}
export interface PluginPreferences {
  plugins: FieldPlugins1
}
export interface FieldPlugins1 {
  [k: string]: PluginPreference
}
export interface ReminderAudio {
  soundVolume?: FieldSoundvolume1
  ttsVolume?: FieldTtsvolume1
  voice?: FieldVoice1
  edgeEnabled?: FieldEdgeenabled1
  edgeVoice?: FieldEdgevoice1
  rate?: FieldRate1
  pitch?: FieldPitch1
  started?: ReminderSound
  ended?: ReminderSound
  soon?: ReminderSound
}
export interface ReminderSound {
  soundEnabled?: FieldSoundenabled1
  sound?: FieldSound1
  ttsEnabled?: FieldTtsenabled1
  ttsText?: FieldTtstext
}
export interface ReminderConfig {
  audio?: ReminderAudio1
  enable?: FieldEnable2
  classStarted?: FieldClassstarted
  classEnded?: FieldClassended
  startingSoon?: FieldStartingsoon
  advanceMinutes?: FieldAdvanceminutes
  startedText?: FieldStartedtext
  endedText?: FieldEndedtext
  soonText?: FieldSoontext
}
export interface ReminderAudio1 {
  soundVolume?: FieldSoundvolume1
  ttsVolume?: FieldTtsvolume1
  voice?: FieldVoice1
  edgeEnabled?: FieldEdgeenabled1
  edgeVoice?: FieldEdgevoice1
  rate?: FieldRate1
  pitch?: FieldPitch1
  started?: ReminderSound
  ended?: ReminderSound
  soon?: ReminderSound
}
export interface WindowInterception {
  rules: FieldRules
}
export interface WindowInterceptionRule {
  exePath: FieldExepath
  className: FieldClassname
  titleContains?: FieldTitlecontains
  enabled?: FieldEnabled4
}
export interface DisplayConfig {
  schema_version?: FieldSchemaVersion
  courseBarConfig: CourseBar
  appearanceConfig?: Appearance
  desktopCountdownConfig?: Countdown
  windowInterceptionConfig?: WindowInterception | null
  pluginConfig?: PluginPreferences | null
  automaticUpdates?: FieldAutomaticupdates
  reminderConfig?: ReminderConfig1
}
export interface ReminderConfig1 {
  audio?: ReminderAudio1
  enable?: FieldEnable2
  classStarted?: FieldClassstarted
  classEnded?: FieldClassended
  startingSoon?: FieldStartingsoon
  advanceMinutes?: FieldAdvanceminutes
  startedText?: FieldStartedtext
  endedText?: FieldEndedtext
  soonText?: FieldSoontext
}
export interface AccountView {
  id: FieldId5
  username: FieldUsername2
  created_at: FieldCreatedAt
  appearance: ConsoleAppearance
  can_manage_plugins?: FieldCanManagePlugins
}
export interface ShareView {
  id: FieldId6
  device_id: FieldDeviceId1
  group_id: FieldGroupId3
  target_name: FieldTargetName
  owner_username: FieldOwnerUsername
  recipient_username: FieldRecipientUsername
  permissions: FieldPermissions2
  status: FieldStatus2
  created_at: FieldCreatedAt1
  updated_at: FieldUpdatedAt
  accepted_at: FieldAcceptedAt
}
export interface GroupView {
  is_owner: FieldIsOwner
  owner_username: FieldOwnerUsername1
  permissions: FieldPermissions3
  share_sources: FieldShareSources
  share_count: FieldShareCount
  id: FieldId7
  name: FieldName12
  created_at: FieldCreatedAt2
}
export interface ChannelView {
  kind: FieldKind3
  generation: FieldGeneration2
  assignment_id: FieldAssignmentId1
  target_version_id: FieldTargetVersionId
  applied_version_id: FieldAppliedVersionId
  applied_generation: FieldAppliedGeneration
  attempt: FieldAttempt1
  status: FieldStatus3
  reason: FieldReason5
}
export interface ReceiptView {
  id: FieldId8
  assignment_id: FieldAssignmentId2
  kind: FieldKind4
  generation: FieldGeneration3
  version_id: FieldVersionId2
  attempt: FieldAttempt2
  result: FieldResult1
  reason: FieldReason6
  created_at: FieldCreatedAt3
}
export interface DevicePublication {
  publisher: FieldPublisher
  created_at: FieldCreatedAt4
  kind: FieldKind5
  generation: FieldGeneration4
  status: FieldStatus4
}
export interface DeviceView {
  is_owner: FieldIsOwner1
  owner_username: FieldOwnerUsername2
  permissions: FieldPermissions4
  share_sources: FieldShareSources1
  share_count: FieldShareCount1
  publications?: FieldPublications
  id: FieldId9
  name: FieldName13
  group_id: FieldGroupId4
  created_at: FieldCreatedAt5
  revoked_at: FieldRevokedAt
  last_seen_at: FieldLastSeenAt
  client_version: FieldClientVersion2
  online: FieldOnline
  channels: FieldChannels
  receipts?: FieldReceipts
}
export interface ResourceView {
  id: FieldId10
  name: FieldName14
  kind: FieldKind6
  revision: FieldRevision2
  archived: FieldArchived1
  created_at: FieldCreatedAt6
  updated_at: FieldUpdatedAt1
  content?: FieldContent3
}
export interface VersionView {
  requires_update_permission?: FieldRequiresUpdatePermission
  id: FieldId11
  resource_id: FieldResourceId
  kind: FieldKind7
  sha256: FieldSha256
  format_version: FieldFormatVersion
}
export interface TargetView {
  assignment_id: FieldAssignmentId3
  device_id: FieldDeviceId2
  device_name: FieldDeviceName
  kind: FieldKind8
  generation: FieldGeneration5
  version_id: FieldVersionId3
  superseded: FieldSuperseded
  status: FieldStatus5
  reason: FieldReason7
}
export interface ReleaseView {
  id: FieldId12
  created_at: FieldCreatedAt7
  note: FieldNote2
  rollback_of: FieldRollbackOf
  versions: FieldVersions
  target_count: FieldTargetCount
  targets?: FieldTargets
}
export interface SyncTarget {
  kind: FieldKind9
  generation: FieldGeneration6
  assignment_id: FieldAssignmentId4
  target_version_id: FieldTargetVersionId1
  applied_version_id: FieldAppliedVersionId1
  applied_generation: FieldAppliedGeneration1
  attempt: FieldAttempt3
  status: FieldStatus6
  reason: FieldReason8
  version_id: FieldVersionId4
  sha256: FieldSha2561
  format_version: FieldFormatVersion1
  compatible: FieldCompatible
  download_url: FieldDownloadUrl
}
export interface SyncView {
  device_id: FieldDeviceId3
  server_time: FieldServerTime
  sync_after_seconds: FieldSyncAfterSeconds
  channels: FieldChannels1
  qt_power?: FieldQtPower
  qt_screen_snapshots?: FieldQtScreenSnapshots
  qt_update?: FieldQtUpdate
  qt_plugin_install?: FieldQtPluginInstall
  qt_remote_reminders?: FieldQtRemoteReminders
}
export interface FieldChannels1 {
  [k: string]: SyncTarget | null
}
export interface ExcludedDevice {
  id: FieldId13
  name: FieldName15
  reason: FieldReason9
}
export interface PreviewDevice {
  id: FieldId14
  name: FieldName16
}
export interface PreviewVersion {
  kind: FieldKind10
  sha256: FieldSha2562
  content: FieldContent4
}
export interface FieldContent4 {
  [k: string]: unknown
}
export interface RuleRisk {
  rule: FieldRule
  actions: FieldActions
}
export interface PreviewView {
  risks?: FieldRisks
  preview_token: FieldPreviewToken2
  devices: FieldDevices
  versions: FieldVersions1
  excluded?: FieldExcluded
}
export interface LoginView {
  account: AccountView
  csrf_token: FieldCsrfToken
}
export interface ResourceSaveView {
  resource: ResourceView
  warnings: FieldWarnings
}
export interface ReceiptSavedView {
  receipt_id: FieldReceiptId
  duplicate: FieldDuplicate
}
export interface PairingView {
  id: FieldId15
  name: FieldName17
  group_id: FieldGroupId5
  expires_at: FieldExpiresAt
  revoked_at: FieldRevokedAt1
  device_id: FieldDeviceId4
  target_device_id?: FieldTargetDeviceId
  created_at: FieldCreatedAt8
  code?: FieldCode1
}
export interface PairResult {
  device_id: FieldDeviceId5
  name: FieldName18
}
export interface CSRFView {
  csrf_token: FieldCsrfToken1
  authenticated: FieldAuthenticated
}
export interface CaptchaView {
  id: FieldId16
  image: FieldImage
  expires_at: FieldExpiresAt1
}
export interface ValidationView {
  content: FieldContent5
  warnings: FieldWarnings1
}
export interface FieldContent5 {
  [k: string]: unknown
}
export interface DatePreviewView {
  special?: FieldSpecial
  schedule_id?: FieldScheduleId
  name?: FieldName19
  error?: FieldError
  matches?: FieldMatches
  classes: FieldClasses2
}
export interface HealthView {
  status: FieldStatus7
}
export interface ErrorDetail {
  code: FieldCode2
  message: FieldMessage3
  details: FieldDetails
  request_id: FieldRequestId2
}
export interface ErrorView {
  error: ErrorDetail
}
export interface Paged {
  items: FieldItems
  total: FieldTotal
  page: FieldPage
  page_size: FieldPageSize
}
export interface OperationView {
  id: FieldId17
  action: FieldAction1
  status: FieldStatus8
  reason: FieldReason10
  dates: FieldDates
  created_at: FieldCreatedAt9
  updated_at: FieldUpdatedAt2
  target_build?: FieldTargetBuild1
  installed_build?: FieldInstalledBuild
  plugin?: PluginInstall | null
  plugin_package?: PluginInstallPackage | null
}
export interface PluginInstallPackage {
  version: FieldVersion1
  size: FieldSize
  sha256: FieldSha2563
  download_path: FieldDownloadPath
  published_at: FieldPublishedAt
  id: FieldId18
  package_version: FieldPackageVersion
}
export interface RuleInfo {
  id: FieldId19
  name: FieldName20
  risks: FieldRisks1
}
export interface DeviceOperationsView {
  rules?: FieldRules1
  telemetry: Telemetry | null
  reported_at: FieldReportedAt
  operations: FieldOperations
  power_available: FieldPowerAvailable
  screen_available: FieldScreenAvailable
  update_available: FieldUpdateAvailable
  plugin_install_available?: FieldPluginInstallAvailable
}
export interface CalendarDay {
  special: FieldSpecial1
  source_id: FieldSourceId
  source_weekday: FieldSourceWeekday1
  source_classes: FieldSourceClasses
  classes: FieldClasses3
  error: FieldError1
}
export interface DateChange {
  date: FieldDate2
  week_id: FieldWeekId1
  before: CalendarDay
  after: CalendarDay
}
export interface OperationPreview {
  rule?: RuleInfo | null
  preview_token: FieldPreviewToken3
  profile_id: FieldProfileId1
  changes: FieldChanges
}
export interface DeviceTask {
  id: FieldId20
  action: FieldAction2
  status: FieldStatus9
  reason: FieldReason11
  dates: FieldDates1
  created_at: FieldCreatedAt10
  updated_at: FieldUpdatedAt3
  target_build?: FieldTargetBuild2
  installed_build?: FieldInstalledBuild1
  plugin?: PluginInstall | null
  plugin_package?: PluginInstallPackage | null
  rule_hash?: FieldRuleHash
  rule_session?: FieldRuleSession1
  operation: OperationRequest
  profile_id: FieldProfileId2
  changes: FieldChanges1
  expires_at: FieldExpiresAt2
}
export interface TaskPollView {
  task: DeviceTask | null
  screen_enabled?: FieldScreenEnabled
}
export interface ScreenView {
  id: FieldId21
  monitor: FieldMonitor1
  closed: FieldClosed
  reason: FieldReason12
}
export interface ScreenTarget {
  id: FieldId22
  monitor: FieldMonitor2
}
export interface ScreenPollView {
  session: ScreenTarget | null
}
export interface DeviceReminderSettingsView {
  device_id: FieldDeviceId6
  device_name: FieldDeviceName1
  online: FieldOnline1
  remote_reminders_supported: FieldRemoteRemindersSupported
  customized: FieldCustomized
  config: DeviceReminderConfig
  updated_at: FieldUpdatedAt4
}
export interface DeviceReminderSettingsApplyView {
  updated_count: FieldUpdatedCount
  device_ids: FieldDeviceIds4
}
export interface RemoteReminderPreferences {
  title?: FieldTitle2
  message?: FieldMessage4
  tts_text?: FieldTtsText2
  ttl_minutes?: FieldTtlMinutes2
  send_mode?: FieldSendMode1
  timezone?: FieldTimezone2
  utc_offset?: FieldUtcOffset2
  time_of_day?: FieldTimeOfDay1
  weekdays?: FieldWeekdays2
  device_ids?: FieldDeviceIds5
  group_ids?: FieldGroupIds4
}
export interface RemoteReminderPreferencesView {
  preferences: RemoteReminderPreferences | null
}
export interface PreviewDowngradedDevice {
  id: FieldId23
  name: FieldName21
  online: FieldOnline2
  legacy_ready: FieldLegacyReady
  reason: FieldReason13
}
export interface PreviewRichDevice {
  id: FieldId24
  name: FieldName22
  online: FieldOnline3
  config: DeviceReminderConfig
}
export interface RemoteReminderPreview {
  preview_token: FieldPreviewToken4
  send_mode: FieldSendMode2
  available_at: FieldAvailableAt
  expires_at: FieldExpiresAt3
  devices: FieldDevices1
  downgraded: FieldDowngraded
}
export interface DeliveryCounts {
  pending?: FieldPending
  delivered?: FieldDelivered
  applied?: FieldApplied1
  expired?: FieldExpired
  failed?: FieldFailed
  canceled?: FieldCanceled
}
export interface RemoteReminderDeliveryView {
  id: FieldId25
  device_id: FieldDeviceId7
  device_name: FieldDeviceName2
  mode: FieldMode2
  status: FieldStatus10
  reason: FieldReason14
  settings_snapshot: DeviceReminderConfig
  operation_id?: FieldOperationId
  dispatched_at: FieldDispatchedAt
  updated_at: FieldUpdatedAt5
}
export interface RemoteReminderView {
  id: FieldId26
  schedule_id: FieldScheduleId1
  send_mode: FieldSendMode3
  title: FieldTitle3
  message: FieldMessage5
  tts_text: FieldTtsText3
  available_at: FieldAvailableAt1
  expires_at: FieldExpiresAt4
  created_at: FieldCreatedAt11
  counts: DeliveryCounts
  deliveries?: FieldDeliveries
}
export interface RemoteReminderCancelView {
  id: FieldId27
  canceled_count: FieldCanceledCount
}
export interface RemoteReminderScheduleView {
  id: FieldId28
  title: FieldTitle4
  message: FieldMessage6
  tts_text: FieldTtsText4
  ttl_minutes: FieldTtlMinutes3
  target_device_ids: FieldTargetDeviceIds
  target_count: FieldTargetCount1
  timezone: FieldTimezone3
  time_of_day: FieldTimeOfDay2
  weekdays: FieldWeekdays3
  end_date: FieldEndDate1
  enabled: FieldEnabled5
  next_run_at: FieldNextRunAt
  last_run_at: FieldLastRunAt
  created_at: FieldCreatedAt12
  updated_at: FieldUpdatedAt6
}
export interface DeviceRemoteReminderPayload {
  delivery_id: FieldDeliveryId
  reminder_id: FieldReminderId
  title: FieldTitle5
  message: FieldMessage7
  tts_text: FieldTtsText5
  display_mode: FieldDisplayMode1
  duration_seconds: FieldDurationSeconds1
  audio: DeviceReminderAudio
  expires_at: FieldExpiresAt5
}
export interface RemoteReminderPollView {
  reminder: DeviceRemoteReminderPayload | null
  poll_after_seconds: FieldPollAfterSeconds
}
export interface RemoteReminderResultView {
  id: FieldId29
  status: FieldStatus11
  reason: FieldReason15
  updated_at: FieldUpdatedAt7
}
export interface PluginMarketListing {
  plugin_id: FieldPluginId1
  name: FieldName23
  version: FieldVersion2
  release_version: FieldReleaseVersion
  author: FieldAuthor
  description: FieldDescription
  icon?: FieldIcon
  icon_path?: FieldIconPath
}
export interface PluginMarketCatalogView {
  items: FieldItems1
  total: FieldTotal1
  page: FieldPage1
  page_size: FieldPageSize1
}
export interface MarketComponent {
  id: FieldId30
  name: FieldName24
  preview_text: FieldPreviewText
}
export interface PluginMarketDownload {
  version: FieldVersion3
  size: FieldSize1
  sha256: FieldSha2564
  download_path: FieldDownloadPath1
  published_at: FieldPublishedAt1
}
export interface PluginMarketReleaseDownload {
  version: FieldVersion4
  size: FieldSize2
  sha256: FieldSha2565
  download_path: FieldDownloadPath2
  published_at: FieldPublishedAt2
  id: FieldId31
  package_version: FieldPackageVersion1
  course_bar_components?: FieldCourseBarComponents
}
export interface PluginMarketDetail {
  plugin_id: FieldPluginId2
  name: FieldName25
  version: FieldVersion5
  release_version: FieldReleaseVersion1
  author: FieldAuthor1
  description: FieldDescription1
  icon?: FieldIcon1
  icon_path?: FieldIconPath1
  permissions: FieldPermissions5
  manifest_version: FieldManifestVersion
  api_version: FieldApiVersion
  versions: FieldVersions2
  releases: FieldReleases
}
export interface FieldPermissions5 {
  [k: string]: unknown
}
export interface PluginMarketSubmissionView {
  id: FieldId32
  repository: FieldRepository1
  tag: FieldTag
  asset: FieldAsset
  plugin_id: FieldPluginId3
  version: FieldVersion6
  name: FieldName26
  icon?: FieldIcon2
  icon_path?: FieldIconPath2
  status: FieldStatus12
  reason: FieldReason16
  release_url: FieldReleaseUrl
  sha256: FieldSha2566
  permissions: FieldPermissions6
  created_at: FieldCreatedAt13
  owner_username?: FieldOwnerUsername3
}
export interface FieldPermissions6 {
  [k: string]: unknown
}
export interface PluginMarketSubmissionsView {
  items: FieldItems2
  total: FieldTotal2
  page: FieldPage2
  page_size: FieldPageSize2
}
