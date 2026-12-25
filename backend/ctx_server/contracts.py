"""Executable API inventory. Request models are the validation source of truth."""

from flask import current_app, has_app_context

from . import operations as ops
from . import plugin_market as market
from . import remote_reminders as reminders
from . import responses as r
from . import schemas as s
from . import screens

OPERATIONS = [
    ("get", "/health/live", None, "none", "存活检查"),
    ("get", "/health/ready", None, "none", "数据库及迁移就绪检查"),
    ("get", "/auth/csrf", None, "none", "初始化页面会话与 CSRF"),
    ("get", "/auth/captcha", None, "cookie", "创建一次性图形验证码"),
    ("post", "/auth/register", s.Credentials, "csrf", "注册并登录"),
    ("post", "/auth/login", s.Credentials, "csrf", "登录"),
    ("get", "/auth/me", None, "cookie", "查询当前账号"),
    ("post", "/auth/appearance", s.ConsoleAppearance, "cookie", "保存当前账号的管理端外观"),
    ("post", "/auth/logout", None, "cookie", "退出"),
    ("post", "/auth/password", s.PasswordChange, "cookie", "修改密码并退出所有会话"),
    ("get", "/shares", None, "cookie", "共享列表"),
    ("post", "/shares", s.ShareInvite, "cookie", "创建共享邀请"),
    ("get", "/shares/{object_id}", None, "cookie", "共享详情"),
    ("patch", "/shares/{object_id}", s.ShareEdit, "cookie", "修改共享权限"),
    ("post", "/shares/{object_id}/accept", None, "cookie", "接受邀请"),
    ("post", "/shares/{object_id}/reject", None, "cookie", "拒绝邀请"),
    ("post", "/shares/{object_id}/leave", None, "cookie", "退出共享"),
    ("delete", "/shares/{object_id}", None, "cookie", "撤回邀请或取消共享"),
    ("get", "/groups", None, "cookie", "分组列表"),
    ("post", "/groups", s.Named, "cookie", "创建分组"),
    ("patch", "/groups/{object_id}", s.Named, "cookie", "分组改名"),
    ("delete", "/groups/{object_id}", None, "cookie", "删除分组并解除成员关系"),
    ("get", "/devices", None, "cookie", "设备列表"),
    ("get", "/devices/{object_id}", None, "cookie", "设备详情及最近 50 条回执"),
    ("patch", "/devices/{object_id}", s.DeviceEdit, "cookie", "设备改名或分组"),
    ("post", "/devices/{object_id}/revoke", None, "cookie", "撤销连接并删除设备记录"),
    ("get", "/pairing-codes", None, "cookie", "配对码记录"),
    ("post", "/pairing-codes", s.PairCodeCreate, "cookie", "生成配对码（仅此次返回明文）"),
    ("post", "/devices/{object_id}/pairing-code", None, "cookie", "为原设备生成重新配对码"),
    ("post", "/pairing-codes/{object_id}/revoke", None, "cookie", "撤销配对码"),
    ("get", "/resources", None, "cookie", "资源列表"),
    ("post", "/resources", s.ResourceCreate, "cookie", "创建资源草稿"),
    ("post", "/resources/import", s.ResourceCreate, "cookie", "导入原生 JSON"),
    ("post", "/resources/validate", s.ResourceValidate, "cookie", "校验并规范化内容，不保存草稿"),
    ("get", "/resources/{object_id}", None, "cookie", "草稿详情"),
    ("patch", "/resources/{object_id}", s.ResourceEdit, "cookie", "乐观并发更新草稿"),
    ("get", "/resources/{object_id}/content", None, "cookie", "下载草稿 JSON"),
    ("get", "/resources/{object_id}/preview", None, "cookie", "指定日期预览"),
    ("post", "/releases/preview", s.ReleaseRequest, "cookie", "固定目标与内容预览"),
    ("post", "/releases", s.ReleaseRequest, "cookie", "幂等发布"),
    ("get", "/releases", None, "cookie", "发布历史"),
    ("get", "/releases/{object_id}", None, "cookie", "发布详情与目标结果"),
    ("post", "/releases/{object_id}/rollback/preview", s.RollbackRequest, "cookie", "回滚预览"),
    ("post", "/releases/{object_id}/rollback", s.RollbackRequest, "cookie", "复制历史内容为新发布"),
    ("get", "/versions/{object_id}/content", None, "either", "下载不可变 UTF-8 JSON 原始字节"),
    ("post", "/device/pair", s.PairClaim, "none", "一次性配对与安全重试"),
    ("post", "/device/sync", s.SyncRequest, "bearer", "设备同步"),
    ("post", "/device/receipts", s.ReceiptRequest, "bearer", "幂等应用回执"),
    ("get", "/devices/{object_id}/operations", None, "cookie", "设备运行状态与近期任务"),
    ("get", "/devices/{object_id}/operations/{operation_id}", None, "cookie", "查询指定设备任务结果"),
    ("get", "/devices/{object_id}/calendar", None, "cookie", "设备生效档案的日期课表"),
    ("post", "/devices/{object_id}/operations/preview", ops.OperationRequest, "cookie", "预览设备操作"),
    ("post", "/devices/{object_id}/operations", ops.SaveOperation, "cookie", "提交设备操作"),
    ("post", "/device/operations/poll", ops.Telemetry, "bearer", "报告运行状态并领取任务"),
    ("post", "/device/operations/{object_id}/result", ops.OperationResult, "bearer", "提交幂等任务回执"),
    ("post", "/device/operations/{object_id}/authorize-plugin-install", ops.PluginInstallAuthorization, "bearer",
     "再次核对设备授权和市场版本"),
    ("post", "/devices/{object_id}/screen", screens.ScreenOpen, "cookie", "请求设备截屏"),
    ("get", "/screen/{object_id}/frame", None, "cookie", "获取设备截屏结果"),
    ("post", "/screen/{object_id}/stop", None, "cookie", "结束截屏请求并清除临时图片"),
    ("post", "/device/screen/poll", None, "bearer", "领取当前待处理的截屏请求"),
    ("post", "/device/screen/{object_id}/frame", None, "bearer", "上传当前截屏请求的一张 JPEG"),
    ("post", "/device/screen/{object_id}/stop", screens.ScreenDeviceStop, "bearer", "报告截屏失败"),
    ("get", "/devices/{object_id}/reminder-settings", None, "cookie", "查询单设备提醒设置"),
    ("put", "/devices/{object_id}/reminder-settings", reminders.DeviceReminderConfig, "cookie", "保存单设备提醒设置"),
    ("post", "/reminders/settings/apply", reminders.DeviceReminderSettingsApply, "cookie", "批量复制设备提醒设置"),
    ("get", "/reminders/preferences", None, "cookie", "读取跨浏览器保存的上次发送参数"),
    ("post", "/reminders/preview", reminders.RemoteReminderRequest, "cookie", "预览远程提醒及设备生效配置"),
    ("post", "/reminders", reminders.RemoteReminderSend, "cookie", "发送立即或定时单次远程提醒"),
    ("get", "/reminders", None, "cookie", "远程提醒发送记录"),
    ("get", "/reminders/{object_id}", None, "cookie", "远程提醒详情"),
    ("post", "/reminders/{object_id}/cancel", None, "cookie", "取消未领取的远程提醒"),
    ("get", "/reminders/schedules", None, "cookie", "周期提醒计划列表"),
    ("post", "/reminders/schedules", reminders.RemoteReminderSend, "cookie", "创建周期提醒计划"),
    ("patch", "/reminders/schedules/{object_id}", reminders.RemoteReminderScheduleEdit, "cookie", "修改或启停周期提醒计划"),
    ("delete", "/reminders/schedules/{object_id}", None, "cookie", "删除周期提醒计划"),
    ("post", "/device/reminders/poll", reminders.RemoteReminderPollRequest, "bearer", "领取待执行的远程提醒"),
    ("post", "/device/reminders/{object_id}/result", reminders.RemoteReminderResult, "bearer", "提交远程提醒回执"),
    ("get", market.PREFIX + "/catalog", None, "none", "搜索已上架插件"),
    ("get", market.PREFIX + "/catalog/{plugin_id}", None, "none", "插件详情和可下载版本"),
    ("get", market.PREFIX + "/catalog/{plugin_id}/versions/{version}/download", None, "none", "下载插件包"),
    ("get", market.PREFIX + "/catalog/{plugin_id}/releases/{object_id}/download", None, "none", "下载指定 Release 的插件包"),
    ("get", market.PREFIX + "/catalog/{plugin_id}/releases/{object_id}/icon", None, "none", "获取已上架插件的自定义图标"),
    ("get", market.PREFIX + "/submissions", None, "cookie", "本人已发布插件列表"),
    ("get", market.PREFIX + "/submissions/{object_id}/icon", None, "cookie", "获取已投稿插件的自定义图标"),
    ("post", market.PREFIX + "/submissions", market.PluginMarketSubmit, "cookie", "发布 GitHub Release 插件"),
    ("post", market.PREFIX + "/submissions/{object_id}/publish", None, "cookie", "重新上架插件版本"),
    ("post", market.PREFIX + "/submissions/{object_id}/unlist", market.PluginMarketUnlist, "cookie", "下架自己的插件版本"),
    ("delete", market.PREFIX + "/submissions/{object_id}", None, "cookie", "删除自己的插件版本记录"),
]

OPERATION_RESPONSES = {
    "device_operations": ops.DeviceOperationsView,
    "device_operation": ops.OperationView,
    "device_calendar": r.DatePreviewView,
    "preview_operation": ops.OperationPreview,
    "enqueue_operation": ops.OperationView,
    "poll_operation": ops.TaskPollView,
    "operation_result": ops.OperationView,
    "authorize_plugin_install": ops.OperationView,
    "open_screen": screens.ScreenView,
    "stop_screen": screens.ScreenView,
    "poll_screen": screens.ScreenPollView,
    "stop_device_screen": screens.ScreenView,
    "device_reminder_settings": reminders.DeviceReminderSettingsView,
    "save_device_reminder_settings": reminders.DeviceReminderSettingsView,
    "apply_reminder_settings": reminders.DeviceReminderSettingsApplyView,
    "reminder_preferences": reminders.RemoteReminderPreferencesView,
    "preview_reminder": reminders.RemoteReminderPreview,
    "send_reminder": reminders.RemoteReminderView,
    "reminder_detail": reminders.RemoteReminderView,
    "cancel_reminder": reminders.RemoteReminderCancelView,
    "create_reminder_schedule": reminders.RemoteReminderScheduleView,
    "edit_reminder_schedule": reminders.RemoteReminderScheduleView,
    "poll_reminder": reminders.RemoteReminderPollView,
    "reminder_result": reminders.RemoteReminderResultView,
    "plugin_market_catalog": market.PluginMarketCatalogView,
    "plugin_market_detail": market.PluginMarketDetail,
    "plugin_market_submissions": market.PluginMarketSubmissionsView,
    "plugin_market_submit": market.PluginMarketSubmissionView,
    "plugin_market_publish": market.PluginMarketSubmissionView,
    "plugin_market_unlist": market.PluginMarketSubmissionView,
}


def wire_schemas():
    classes = {schema.__name__: schema for _, _, schema, _, _ in OPERATIONS if schema}
    classes.update(NativeProfile=s.NativeProfile, DisplayConfig=s.DisplayConfig)
    classes.update({model.__name__: model for model in r.RESPONSE_MODELS})
    classes.update({model.__name__: model for model in OPERATION_RESPONSES.values()})
    classes.update({
        model.__name__: model
        for model in (
            market.PluginMarketListing,
            market.PluginMarketDownload,
            market.PluginMarketReleaseDownload,
            reminders.RemoteReminderView,
            reminders.RemoteReminderScheduleView,
            reminders.RemoteReminderDeliveryView,
            reminders.DeviceRemoteReminderPayload,
            reminders.RemoteReminderPreferences,
        )
    })
    return {name: schema.model_json_schema() for name, schema in classes.items()}


def build_openapi():
    components = {}
    for name, schema in wire_schemas().items():
        components.update(schema.pop("$defs", {}))
        components[name] = schema
    # Pydantic local references become OpenAPI component references.
    import json

    components = json.loads(json.dumps(components).replace("#/$defs/", "#/components/schemas/"))
    paths = {}
    for method, path, schema, auth, summary in OPERATIONS:
        endpoint = ""
        if has_app_context():
            endpoint = next(
                (
                    rule.endpoint.split(".")[-1]
                    for rule in current_app.url_map.iter_rules()
                    if rule.rule.removeprefix("/api/v1").replace("<", "{").replace(">", "}") == path
                    and method.upper() in rule.methods
                ),
                "",
            )
        response = OPERATION_RESPONSES.get(endpoint) or r.RESPONSE_MAP.get(endpoint)
        data_schema = {"$ref": f"#/components/schemas/{response.__name__}"} if response else {"type": "object"}
        paged = {
            "shares": "ShareView",
            "devices": "DeviceView",
            "groups": "GroupView",
            "resources": "ResourceView",
            "releases": "ReleaseView",
            "pairing_codes": "PairingView",
            "list_reminders": "RemoteReminderView",
            "list_reminder_schedules": "RemoteReminderScheduleView",
        }
        if endpoint in paged:
            data_schema = {
                "allOf": [{"$ref": "#/components/schemas/Paged"}],
                "properties": {
                    "items": {"type": "array", "items": {"$ref": "#/components/schemas/" + paged[endpoint]}}
                },
            }
        raw = path.endswith("/content")
        created = endpoint in {
            "register",
            "create_share",
            "create_group",
            "create_pairing",
            "create_repair_pairing",
            "pair_device",
            "create_resource",
            "publish",
            "rollback_release",
            "enqueue_operation",
            "open_screen",
            "send_reminder",
            "create_reminder_schedule",
        }
        success_schema = {
            "type": "object",
            "required": ["data"],
            "additionalProperties": False,
            "properties": {"data": data_schema},
        }
        operation = {
            "summary": summary,
            "operationId": method + path.replace("/", "_").replace("{", "").replace("}", ""),
            "responses": {
                "201" if created else "200": {
                    "description": "不可变 JSON 原始字节" if raw else "成功响应",
                    "content": {
                        "application/json": {"schema": {"type": "object"} if raw else success_schema}
                    },
                },
                "default": {
                    "description": "统一错误",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorView"}}},
                },
            },
        }
        parameters = []
        for parameter in ("object_id", "operation_id", "plugin_id", "version"):
            if f"{{{parameter}}}" not in path:
                continue
            parameters.append(
                {
                    "name": parameter,
                    "in": "path",
                    "required": True,
                    "schema": (
                        {"type": "string", "pattern": "^[a-f0-9]{32}$"}
                        if parameter in ("object_id", "operation_id") else {"type": "string", "maxLength": 128}
                    ),
                }
            )
        if method not in ("get", "head") and auth in ("cookie", "csrf"):
            parameters.append(
                {"name": "X-CSRF-Token", "in": "header", "required": True, "schema": {"type": "string"}}
            )
        if path == "/releases" and method == "post" or path.endswith("/rollback"):
            parameters.extend(
                {"name": name, "in": "header", "required": True, "schema": {"type": "string"}}
                for name in ("Idempotency-Key", "X-Preview-Token")
            )
            parameters.append({
                "name": "X-Confirm-Risk", "in": "header", "required": False,
                "description": "预览含高风险自动化时必须二次确认并传入 yes",
                "schema": {"type": "string", "enum": ["yes", "no"]},
            })
        if method == "get" and path in (
            "/devices", "/groups", "/shares", "/resources", "/releases", "/pairing-codes",
            "/reminders", "/reminders/schedules",
            market.PREFIX + "/catalog", market.PREFIX + "/submissions",
        ):
            parameters.extend(
                {
                    "name": name,
                    "in": "query",
                    "schema": {"type": "integer", "minimum": 1, "maximum": maximum, "default": default},
                }
                for name, maximum, default in (("page", 2147483647, 1), ("page_size", 100, 20))
            )
        if path.endswith(("/preview", "/calendar")) and method == "get":
            parameters.extend(
                [
                    {
                        "name": "date",
                        "in": "query",
                        "required": True,
                        "schema": {"type": "string", "format": "date"},
                    },
                    {"name": "schedule_id", "in": "query", "schema": {"type": "string"}},
                ]
            )
        if path == "/screen/{object_id}/frame":
            operation["responses"]["200"] = {
                "description": "当前请求的 JPEG 截图",
                "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
            }
            operation["responses"]["204"] = {"description": "设备尚未提交截图"}
        elif path == "/device/screen/{object_id}/frame":
            del operation["responses"]["200"]
            operation["responses"]["204"] = {"description": "已接收截图"}
            operation["requestBody"] = {
                "required": True,
                "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
            }
        if endpoint in ("plugin_market_download", "plugin_market_release_download"):
            operation["responses"]["200"] = {
                "description": "已上架的 .ctxpkg 原始字节",
                "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
            }
        if endpoint in ("plugin_market_release_icon", "plugin_market_submission_icon"):
            operation["responses"]["200"] = {
                "description": "归一化后的 PNG 插件图标",
                "content": {"image/png": {"schema": {"type": "string", "format": "binary"}}},
            }
        if endpoint == "plugin_market_submit":
            operation["responses"]["201"] = operation["responses"]["200"]
        filters = {
            "/devices": ["q", "group_id", "revoked", "scope"],
            "/groups": ["scope"],
            "/shares": ["direction", "status"],
            "/resources": ["q", "kind", "archived"],
            "/releases": ["device_id"],
            "/reminders": ["device_id"],
            "/reminders/schedules": ["device_id"],
            market.PREFIX + "/catalog": ["q"],
        }
        if method == "get" and path in filters:
            parameters.extend(
                {"name": name, "in": "query", "schema": {"type": "string"}} for name in filters[path]
            )
        if parameters:
            operation["parameters"] = parameters
        if schema:
            operation["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {"schema": {"$ref": f"#/components/schemas/{schema.__name__}"}}
                },
            }
        operation["security"] = {
            "cookie": [{"cookieAuth": []}],
            "csrf": [{"cookieAuth": []}],
            "bearer": [{"deviceAuth": []}],
            "either": [{"cookieAuth": []}, {"deviceAuth": []}],
            "none": [],
        }[auth]
        paths.setdefault(path, {})[method] = operation
    return {
        "openapi": "3.1.0",
        "info": {"title": "CTX-Server API", "version": "0.1.0"},
        "servers": [{"url": "/api/v1"}],
        "paths": paths,
        "components": {
            "schemas": components,
            "securitySchemes": {
                "cookieAuth": {"type": "apiKey", "in": "cookie", "name": "ctx_session"},
                "deviceAuth": {"type": "http", "scheme": "bearer"},
            },
        },
    }
