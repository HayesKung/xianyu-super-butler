import React, { useEffect, useState } from 'react';
import { getSystemSettings, updateSystemSettings, getPushConfig, updatePushConfig, testPush } from '../services/api';
import { SystemSettings } from '../types';
import {
  Bot, Save, Lock, Sparkles, Mail, Settings as SettingsIcon,
  Eye, EyeOff, RefreshCw, Database, ToggleLeft, ToggleRight, Bell, Send
} from 'lucide-react';

const Settings: React.FC = () => {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  // API Key 仅在编辑时输入新值，不回显完整 Key
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [showSmtpPassword, setShowSmtpPassword] = useState(false);

  // 实时推送配置（凭据仅存本机，不回显）
  const [pushConfig, setPushConfig] = useState<any>(null);
  const [pushTokenInput, setPushTokenInput] = useState('');
  const [pushWebhookInput, setPushWebhookInput] = useState('');
  const [pushChatIdsInput, setPushChatIdsInput] = useState('');
  const [pushProxyInput, setPushProxyInput] = useState('http://127.0.0.1:10808');
  const [pushSaving, setPushSaving] = useState(false);
  const [pushTesting, setPushTesting] = useState(false);

  useEffect(() => {
    loadSettings();
    loadPushConfig();
  }, []);

  const loadPushConfig = () => {
    getPushConfig().then(cfg => {
      setPushConfig(cfg);
      setPushChatIdsInput((cfg.telegram_chat_ids || []).join(', '));
      setPushProxyInput(cfg.proxy || 'http://127.0.0.1:10808');
    }).catch(() => {});
  };

  const handleSavePush = async () => {
    if (!pushConfig) return;
    setPushSaving(true);
    try {
      const payload: any = {
        enabled: pushConfig.enabled,
        channel: pushConfig.channel,
        telegram_chat_ids: pushChatIdsInput,
        proxy: pushProxyInput.trim() || 'http://127.0.0.1:10808'
      };
      if (pushTokenInput.trim()) payload.telegram_bot_token = pushTokenInput.trim();
      if (pushWebhookInput.trim()) payload.wecom_webhook = pushWebhookInput.trim();
      await updatePushConfig(payload);
      setPushTokenInput('');
      setPushWebhookInput('');
      alert('推送配置已保存到本机');
      loadPushConfig();
    } catch (e) {
      alert('推送配置保存失败：' + (e as Error).message);
    } finally {
      setPushSaving(false);
    }
  };

  const handleTestPush = async () => {
    setPushTesting(true);
    try {
      const res: any = await testPush();
      alert(res?.message || (res?.success ? '测试推送已发送' : '测试推送未发送'));
    } catch (e) {
      alert('测试推送失败：' + (e as Error).message);
    } finally {
      setPushTesting(false);
    }
  };

  const loadSettings = () => {
    setLoading(true);
    getSystemSettings().then(setSettings).finally(() => setLoading(false));
  };

  const handleSave = async () => {
      if(!settings) return;
      setSaving(true);
      try {
        const payload: Record<string, any> = { ...settings };
        delete payload.ai_api_key;
        delete payload.ai_api_key_configured;
        const newKey = apiKeyInput.trim();
        if (newKey) payload.ai_api_key = newKey;
        await updateSystemSettings(payload);
        setApiKeyInput('');
        alert('系统配置已保存');
        loadSettings();
      } catch (e) {
        alert('保存失败：' + (e as Error).message);
      } finally {
        setSaving(false);
      }
  };

  if (!settings) return <div className="p-8 text-center text-gray-400">加载配置中...</div>;

  return (
    <div className="max-w-6xl mx-auto space-y-8 animate-fade-in pb-24">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 bg-gray-100 rounded-2xl flex items-center justify-center">
              <SettingsIcon className="w-6 h-6 text-gray-600" />
          </div>
          <div>
              <h2 className="text-3xl font-extrabold text-gray-900">系统设置</h2>
              <p className="text-gray-500 mt-1 text-sm font-medium">配置全局自动化规则与系统参数</p>
          </div>
        </div>
        <button
          onClick={loadSettings}
          className="px-4 py-2 bg-gray-100 hover:bg-gray-200 rounded-xl font-bold text-gray-700 flex items-center gap-2 transition-colors"
        >
          <RefreshCw className="w-4 h-4" />
          刷新
        </button>
      </div>

      {/* 浏览器接管模式（定版架构：停用 Token WebSocket，管家仅做规则与台账） */}
      <section className="ios-card rounded-[2rem] p-6 bg-white">
        <div className="flex items-center justify-between gap-4 p-4 bg-yellow-50 rounded-xl">
          <div>
            <div className="font-bold text-gray-900">浏览器接管模式</div>
            <div className="text-xs text-gray-500 mt-1">
              开启后停用 Token WebSocket 连接与重连，管家仅提供规则/台账；消息由本地已登录 Chrome 与专职成员处理。
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSettings({ ...settings, browser_mode: String(settings.browser_mode) === 'true' ? 'false' : 'true' })}
            className={`w-14 h-8 rounded-full transition-all relative flex-shrink-0 ${
              String(settings.browser_mode) === 'true' ? 'bg-[#FFE815]' : 'bg-gray-300'
            }`}
          >
            <div className={`w-6 h-6 bg-white rounded-full absolute top-1 transition-all shadow-md ${
              String(settings.browser_mode) === 'true' ? 'left-7' : 'left-1'
            }`} />
          </button>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Left Column */}
        <div className="space-y-8">
          {/* Basic Settings */}
          <section className="space-y-4">
            <h3 className="text-lg font-extrabold text-gray-800 flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-gray-100 text-gray-600">
                    <Database className="w-4 h-4" />
                </div>
                基础设置
            </h3>

            <div className="ios-card rounded-[2rem] p-6 bg-white space-y-4">
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-xl">
                <div>
                  <div className="font-bold text-gray-900">允许用户注册</div>
                  <div className="text-xs text-gray-500 mt-1">开启后允许新用户注册账号</div>
                </div>
                <button
                  onClick={() => setSettings({...settings, registration_enabled: !settings.registration_enabled})}
                  className={`w-14 h-8 rounded-full transition-all relative ${
                    settings.registration_enabled ? 'bg-[#FFE815]' : 'bg-gray-300'
                  }`}
                >
                  <div
                    className={`w-6 h-6 bg-white rounded-full absolute top-1 transition-all shadow-md ${
                      settings.registration_enabled ? 'left-7' : 'left-1'
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-xl">
                <div>
                  <div className="font-bold text-gray-900">显示默认登录信息</div>
                  <div className="text-xs text-gray-500 mt-1">登录页面显示默认账号密码提示</div>
                </div>
                <button
                  onClick={() => setSettings({...settings, show_default_login_info: !settings.show_default_login_info})}
                  className={`w-14 h-8 rounded-full transition-all relative ${
                    settings.show_default_login_info ? 'bg-[#FFE815]' : 'bg-gray-300'
                  }`}
                >
                  <div
                    className={`w-6 h-6 bg-white rounded-full absolute top-1 transition-all shadow-md ${
                      settings.show_default_login_info ? 'left-7' : 'left-1'
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-xl">
                <div>
                  <div className="font-bold text-gray-900">登录滑动验证码</div>
                  <div className="text-xs text-gray-500 mt-1">开启后账号密码登录需要完成滑动验证</div>
                </div>
                <button
                  onClick={() => setSettings({...settings, login_captcha_enabled: !settings.login_captcha_enabled})}
                  className={`w-14 h-8 rounded-full transition-all relative ${
                    settings.login_captcha_enabled ? 'bg-[#FFE815]' : 'bg-gray-300'
                  }`}
                >
                  <div
                    className={`w-6 h-6 bg-white rounded-full absolute top-1 transition-all shadow-md ${
                      settings.login_captcha_enabled ? 'left-7' : 'left-1'
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-xl">
                <div>
                  <div className="font-bold text-gray-900">启用商品自动同步</div>
                  <div className="text-xs text-gray-500 mt-1">定时自动获取商品信息到本地数据库</div>
                </div>
                <button
                  onClick={() => setSettings({...settings, item_sync_enabled: !settings.item_sync_enabled})}
                  className={`w-14 h-8 rounded-full transition-all relative ${
                    settings.item_sync_enabled ? 'bg-[#FFE815]' : 'bg-gray-300'
                  }`}
                >
                  <div
                    className={`w-6 h-6 bg-white rounded-full absolute top-1 transition-all shadow-md ${
                      settings.item_sync_enabled ? 'left-7' : 'left-1'
                    }`}
                  />
                </button>
              </div>

              <div className="space-y-3 px-4">
                <label className="block text-sm font-bold text-gray-800">商品同步间隔（分钟）</label>
                <input
                  type="number"
                  value={Math.round((settings.item_sync_interval || 600) / 60)}
                  onChange={(e) => {
                    const minutes = parseInt(e.target.value) || 10;
                    setSettings({...settings, item_sync_interval: minutes * 60});
                  }}
                  className="w-full ios-input px-4 py-3 rounded-xl"
                  min="1"
                  max="1440"
                />
                <p className="text-xs text-gray-500">建议：10-60分钟</p>
              </div>

              <div className="space-y-3 px-4">
                <label className="block text-sm font-bold text-gray-800">每次最多同步页数</label>
                <input
                  type="number"
                  value={settings.item_sync_max_pages || 5}
                  onChange={(e) => setSettings({...settings, item_sync_max_pages: parseInt(e.target.value) || 5})}
                  className="w-full ios-input px-4 py-3 rounded-xl"
                  min="1"
                  max="50"
                />
                <p className="text-xs text-gray-500">每页20个商品</p>
              </div>
            </div>
          </section>

          {/* AI Configuration */}
          <section className="space-y-4">
            <h3 className="text-lg font-extrabold text-gray-800 flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-[#FFE815] text-black">
                    <Sparkles className="w-4 h-4" />
                </div>
                AI 智能回复配置
            </h3>

            <div className="ios-card rounded-[2rem] p-6 bg-white space-y-6">
              <div className="space-y-3">
                <label className="block text-sm font-bold text-gray-800">API 地址</label>
                <input
                  type="text"
                  value={settings.ai_api_url || 'https://api.openai.com/v1'}
                  onChange={e => setSettings({...settings, ai_api_url: e.target.value})}
                  className="w-full ios-input px-4 py-3 rounded-xl text-sm"
                  placeholder="https://api.openai.com/v1"
                />
                <p className="text-xs text-gray-500">无需补全 /chat/completions</p>
              </div>

              <div className="space-y-3">
                <label className="block text-sm font-bold text-gray-800">API Key</label>
                <input
                  type="password"
                  autoComplete="new-password"
                  value={apiKeyInput}
                  onChange={e => setApiKeyInput(e.target.value)}
                  className="w-full ios-input px-4 py-3 rounded-xl font-mono text-sm"
                  placeholder={settings.ai_api_key_configured ? '已保存，留空不修改；输入新 Key 以替换' : 'sk-...'}
                />
                <p className="text-xs text-gray-500">Key 仅存本机数据库，不回显完整内容</p>
              </div>

              <div className="space-y-3">
                <label className="block text-sm font-bold text-gray-800">模型</label>
                <select
                  value={settings.ai_model || 'gpt-6-luna'}
                  onChange={e => setSettings({...settings, ai_model: e.target.value})}
                  className="w-full ios-input px-4 py-3 rounded-xl"
                >
                  <option value="gpt-6-luna">GPT-6 Luna（推荐）</option>
                  <option value="gpt-4o-mini">GPT-4o mini</option>
                  <option value="qwen-plus">通义千问 Plus</option>
                  <option value="qwen-turbo">通义千问 Turbo</option>
                  <option value="gpt-3.5-turbo">GPT-3.5 Turbo</option>
                  <option value="gpt-4">GPT-4</option>
                </select>
              </div>

              <div className="space-y-3">
                <label className="block text-sm font-bold text-gray-800">默认自动回复内容</label>
                <textarea
                  className="w-full ios-input px-4 py-3 rounded-xl min-h-[100px] text-sm resize-none"
                  value={settings.default_reply || ''}
                  onChange={e => setSettings({...settings, default_reply: e.target.value})}
                  placeholder="设置默认的自动回复内容..."
                ></textarea>
              </div>

              <div className="p-3 bg-amber-50 rounded-xl text-xs text-amber-700">
                <strong>常见 AI 服务:</strong>
                <ul className="list-disc list-inside mt-1 space-y-0.5">
                  <li>阿里云通义千问: https://dashscope.aliyuncs.com/compatible-mode/v1</li>
                  <li>OpenAI: https://api.openai.com/v1</li>
                </ul>
              </div>
            </div>
          </section>

          {/* 实时消息推送 */}
          <section className="space-y-4">
            <h3 className="text-lg font-extrabold text-gray-800 flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-gray-100 text-gray-600">
                    <Bell className="w-4 h-4" />
                </div>
                实时消息推送
            </h3>

            <div className="ios-card rounded-[2rem] p-6 bg-white space-y-5">
              <div className="flex items-center justify-between p-4 bg-gray-50 rounded-xl">
                <div>
                  <div className="font-bold text-gray-900">启用实时推送</div>
                  <div className="text-xs text-gray-500 mt-1">新买家咨询、新订单、发货结果、退款/投诉等关键词实时通知</div>
                </div>
                <button
                  type="button"
                  onClick={() => setPushConfig({ ...pushConfig, enabled: !pushConfig?.enabled })}
                  className={`w-14 h-8 rounded-full transition-all relative ${
                    pushConfig?.enabled ? 'bg-[#FFE815]' : 'bg-gray-300'
                  }`}
                >
                  <div className={`w-6 h-6 bg-white rounded-full absolute top-1 transition-all shadow-md ${
                    pushConfig?.enabled ? 'left-7' : 'left-1'
                  }`} />
                </button>
              </div>

              <div className="space-y-2">
                <label className="block text-sm font-bold text-gray-800">推送渠道</label>
                <select
                  value={pushConfig?.channel || 'telegram'}
                  onChange={e => setPushConfig({ ...pushConfig, channel: e.target.value })}
                  className="w-full ios-input px-4 py-3 rounded-xl"
                >
                  <option value="telegram">Telegram Bot（优先）</option>
                  <option value="wecom">企业微信群机器人（备选）</option>
                </select>
              </div>

              {(pushConfig?.channel || 'telegram') === 'telegram' && (
                <>
                  <div className="space-y-2">
                    <label className="block text-sm font-bold text-gray-800">Telegram Bot Token</label>
                    <input
                      type="password"
                      autoComplete="new-password"
                      value={pushTokenInput}
                      onChange={e => setPushTokenInput(e.target.value)}
                      className="w-full ios-input px-4 py-3 rounded-xl font-mono text-sm"
                      placeholder={pushConfig?.telegram_bot_token_configured ? '已保存，留空不修改；输入新 Token 以替换' : '由海哥本机填入，例如 @newinfoxxbot 的 Token'}
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="block text-sm font-bold text-gray-800">接收 Chat ID（多个用逗号分隔）</label>
                    <input
                      type="text"
                      value={pushChatIdsInput}
                      onChange={e => setPushChatIdsInput(e.target.value)}
                      className="w-full ios-input px-4 py-3 rounded-xl text-sm"
                      placeholder="海哥的 Chat ID, 小m的 Chat ID"
                    />
                  </div>
                  <div className="space-y-2">
                    <label className="block text-sm font-bold text-gray-800">Telegram 代理（本机 v2ray）</label>
                    <input
                      type="text"
                      value={pushProxyInput}
                      onChange={e => setPushProxyInput(e.target.value)}
                      className="w-full ios-input px-4 py-3 rounded-xl font-mono text-sm"
                      placeholder="http://127.0.0.1:10808"
                    />
                    <p className="text-xs text-gray-500">Telegram 请求强制经此代理出网，默认本机 v2ray 10808；企业微信走直连。</p>
                  </div>
                </>
              )}

              {pushConfig?.channel === 'wecom' && (
                <div className="space-y-2">
                  <label className="block text-sm font-bold text-gray-800">企业微信群机器人 Webhook</label>
                  <input
                    type="password"
                    autoComplete="new-password"
                    value={pushWebhookInput}
                    onChange={e => setPushWebhookInput(e.target.value)}
                    className="w-full ios-input px-4 py-3 rounded-xl font-mono text-sm"
                    placeholder={pushConfig?.wecom_webhook_configured ? '已保存，留空不修改；输入新 Webhook 以替换' : 'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...'}
                  />
                </div>
              )}

              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  disabled={pushSaving || !pushConfig}
                  onClick={handleSavePush}
                  className="flex-1 ios-btn-primary px-6 py-3 rounded-xl font-bold flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  <Save className="w-4 h-4" />
                  保存推送配置
                </button>
                <button
                  type="button"
                  disabled={pushTesting || !pushConfig}
                  onClick={handleTestPush}
                  className="flex-1 px-6 py-3 rounded-xl font-bold bg-gray-900 text-white hover:bg-gray-800 flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  <Send className="w-4 h-4" />
                  发送测试推送
                </button>
              </div>

              <p className="text-xs text-gray-500">凭据仅存本机 push_config.json（gitignore），日志不记录 Token / Webhook；同买家 5 分钟内消息合并防刷屏。</p>
            </div>
          </section>
        </div>

        {/* Right Column */}
        <div className="space-y-8">
          {/* SMTP Settings */}
          <section className="space-y-4">
            <h3 className="text-lg font-extrabold text-gray-800 flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-blue-100 text-blue-600">
                    <Mail className="w-4 h-4" />
                </div>
                SMTP 邮件配置
            </h3>

            <div className="ios-card rounded-[2rem] p-6 bg-white space-y-6">
              <p className="text-sm text-gray-500">配置SMTP服务器用于发送注册验证码等邮件通知</p>

              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-3">
                  <label className="block text-sm font-bold text-gray-800">SMTP服务器</label>
                  <input
                    type="text"
                    value={settings.smtp_server || ''}
                    onChange={e => setSettings({...settings, smtp_server: e.target.value})}
                    placeholder="smtp.qq.com"
                    className="w-full ios-input px-4 py-3 rounded-xl text-sm"
                  />
                </div>
                <div className="space-y-3">
                  <label className="block text-sm font-bold text-gray-800">SMTP端口</label>
                  <input
                    type="number"
                    value={settings.smtp_port || 587}
                    onChange={e => setSettings({...settings, smtp_port: parseInt(e.target.value)})}
                    placeholder="587"
                    className="w-full ios-input px-4 py-3 rounded-xl text-sm"
                  />
                </div>
              </div>

              <div className="space-y-3">
                <label className="block text-sm font-bold text-gray-800">发件邮箱</label>
                <input
                  type="email"
                  value={settings.smtp_user || ''}
                  onChange={e => setSettings({...settings, smtp_user: e.target.value})}
                  placeholder="your-email@qq.com"
                  className="w-full ios-input px-4 py-3 rounded-xl text-sm"
                />
              </div>

              <div className="space-y-3">
                <label className="block text-sm font-bold text-gray-800">邮箱密码/授权码</label>
                <div className="relative">
                  <input
                    type={showSmtpPassword ? 'text' : 'password'}
                    value={settings.smtp_password || ''}
                    onChange={e => setSettings({...settings, smtp_password: e.target.value})}
                    placeholder="输入密码或授权码"
                    className="w-full ios-input px-4 py-3 pr-12 rounded-xl text-sm"
                  />
                  <button
                    type="button"
                    onClick={() => setShowSmtpPassword(!showSmtpPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 p-2 text-gray-400 hover:text-gray-600 transition-colors"
                  >
                    {showSmtpPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <p className="text-xs text-gray-500">QQ邮箱需要使用授权码</p>
              </div>

              <div className="space-y-3">
                <label className="block text-sm font-bold text-gray-800">发件人显示名（可选）</label>
                <input
                  type="text"
                  value={settings.smtp_from || ''}
                  onChange={e => setSettings({...settings, smtp_from: e.target.value})}
                  placeholder="闲鱼自动回复系统"
                  className="w-full ios-input px-4 py-3 rounded-xl text-sm"
                />
              </div>
            </div>
          </section>
        </div>
      </div>

      {/* Save Button */}
      <div className="fixed bottom-10 right-10 z-30">
        <button
            onClick={handleSave}
            disabled={saving}
            className="ios-btn-primary px-10 py-5 rounded-[2rem] text-lg shadow-2xl shadow-yellow-200 flex items-center gap-3 transform hover:scale-105 active:scale-95 transition-all disabled:opacity-70"
        >
            <Save className="w-6 h-6" />
            {saving ? '保存中...' : '保存所有配置'}
        </button>
      </div>
    </div>
  );
};

export default Settings;
