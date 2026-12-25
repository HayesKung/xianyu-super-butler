import React, { useEffect, useState } from 'react';
import { Activity, AlertTriangle, CheckCircle2, Clock, RefreshCw, ShieldAlert, ToggleLeft, ToggleRight } from 'lucide-react';
import { getHealthStatus, setAutoLoopSwitch, syncLedgerCount } from '../services/api';

const HealthStatus: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [expected, setExpected] = useState('');

  const load = async () => {
    try {
      const res = await getHealthStatus();
      setData(res);
      setExpected(String(res?.expected_on_sale || ''));
      setError('');
    } catch (e: any) {
      setError(e?.message || '读取健康状态失败');
    }
  };

  useEffect(() => { load(); }, []);

  const handleSwitch = async (enable: boolean) => {
    setBusy(true); setNotice(''); setError('');
    try {
      await setAutoLoopSwitch(enable);
      setNotice(enable ? '自动发送已开启（请先完成 3 天日志验收与海哥确认）' : '自动发送已关闭；发现+通知仍保留');
      await load();
    } catch (e: any) {
      setError(e?.message || '切换总开关失败');
    } finally { setBusy(false); }
  };

  const handleLedger = async () => {
    const n = parseInt(expected, 10);
    if (!n || n <= 0) { setError('在售件数须为正整数'); return; }
    setBusy(true); setNotice(''); setError('');
    try {
      const res = await syncLedgerCount(n);
      setNotice(res?.consistent ? '台账与在售口径一致' : '台账与在售口径不一致：将停自动答价/库存');
      await load();
    } catch (e: any) {
      setError(e?.message || '同步在售口径失败');
    } finally { setBusy(false); }
  };

  const signals = data?.signals || {};
  const row = (key: string, label: string, value: string, ok: boolean, threshold: string) => (
    <div className="flex items-center justify-between p-4 rounded-2xl bg-gray-50 border border-gray-100">
      <div className="flex items-center gap-3">
        {ok ? <CheckCircle2 className="w-5 h-5 text-emerald-500" /> : <AlertTriangle className="w-5 h-5 text-amber-500" />}
        <div>
          <div className="text-sm font-bold text-gray-900">{label}</div>
          <div className="text-xs text-gray-500">{value || '暂无记录'} · 阈值：{threshold}</div>
        </div>
      </div>
      <span className={`text-xs font-bold px-3 py-1 rounded-full ${ok ? 'bg-emerald-50 text-emerald-600' : 'bg-amber-50 text-amber-600'}`}>
        {ok ? '正常' : '异常/待确认'}
      </span>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-extrabold text-gray-900 flex items-center gap-2">
            <Activity className="w-6 h-6 text-[#FFB800]" /> 健康状态与自动闭环开关
          </h2>
          <p className="text-sm text-gray-500 mt-1">期0 三信号监控 · 期1 白名单自动发送总开关（默认关，不接触任何凭据）</p>
        </div>
        <button onClick={load} className="flex items-center gap-2 px-4 py-2 rounded-xl bg-white border border-gray-200 text-sm font-bold text-gray-700 hover:bg-gray-50">
          <RefreshCw className="w-4 h-4" /> 刷新
        </button>
      </div>

      {notice && <div className="p-3 rounded-xl bg-emerald-50 text-emerald-700 text-sm font-bold">{notice}</div>}
      {error && <div className="p-3 rounded-xl bg-red-50 text-red-600 text-sm font-bold">{error}</div>}

      <div className="bg-white rounded-3xl p-6 border border-gray-100 shadow-sm space-y-3">
        <h3 className="text-base font-extrabold text-gray-900">期0 · 三信号</h3>
        {row('heartbeat', '① watcher 最近心跳', signals.watcher_heartbeat?.last, !!signals.watcher_heartbeat?.ok, signals.watcher_heartbeat?.threshold || '15 分钟')}
        {row('message', '② 最近一条买家消息', signals.last_buyer_message?.last, true, signals.last_buyer_message?.threshold || '仅展示')}
        {row('anomaly', '③ 最近鉴权/页面异常', signals.page_anomaly?.last_type
          ? `${signals.page_anomaly.last_type} · ${signals.page_anomaly.last_at} · 连续 ${signals.page_anomaly.streak} 轮`
          : '', !!signals.page_anomaly?.ok, signals.page_anomaly?.threshold || '连续 3 轮')}
        <p className="text-xs text-gray-400 flex items-center gap-1 pt-2">
          <Clock className="w-3.5 h-3.5" /> 心跳 &gt;15 分钟或异常连续 3 轮时经 Telegram 通知海哥+小m可见通道；仅通知，不自动重登/扫码。
        </p>
      </div>

      <div className="bg-white rounded-3xl p-6 border border-gray-100 shadow-sm space-y-4">
        <h3 className="text-base font-extrabold text-gray-900">期1 · 自动发送总开关</h3>
        <div className="flex items-center justify-between p-4 rounded-2xl bg-gray-50 border border-gray-100">
          <div className="flex items-center gap-3">
            {data?.auto_reply_enabled
              ? <ToggleRight className="w-7 h-7 text-emerald-500" />
              : <ToggleLeft className="w-7 h-7 text-gray-400" />}
            <div>
              <div className="text-sm font-bold text-gray-900">自动发送：{data?.auto_reply_enabled ? '开启' : '关闭（默认）'}</div>
              <div className="text-xs text-gray-500">开关文件：{data?.switch_file || 'data/auto_reply_enabled.txt'} · 关闭后零自动发送，发现+通知保留</div>
            </div>
          </div>
          <button
            disabled={busy}
            onClick={() => handleSwitch(!data?.auto_reply_enabled)}
            className={`px-5 py-2.5 rounded-xl text-sm font-bold text-white disabled:opacity-60 ${data?.auto_reply_enabled ? 'bg-red-500 hover:bg-red-600' : 'bg-emerald-500 hover:bg-emerald-600'}`}
          >
            {data?.auto_reply_enabled ? '一键关闭自动发送' : '开启自动发送'}
          </button>
        </div>
        {data?.auto_loop?.risk_halt && (
          <div className="p-4 rounded-2xl bg-red-50 border border-red-100 flex items-center gap-3 text-red-700 text-sm font-bold">
            <ShieldAlert className="w-5 h-5" /> 风控停发中：{data.auto_loop.risk_reason || '检测到风控提示'}；不重试绕过，需人工核验后解除。
          </div>
        )}
        <div className="flex items-end gap-3">
          <div className="flex-1">
            <label className="block text-xs font-bold text-gray-600 mb-1">在售件数口径（以管家台账为准）</label>
            <input
              type="number" min={1} value={expected} onChange={e => setExpected(e.target.value)}
              className="w-full ios-input rounded-xl px-4 py-2.5 text-sm"
              placeholder="例如 9"
            />
          </div>
          <button disabled={busy} onClick={handleLedger} className="px-4 py-2.5 rounded-xl bg-[#FFE815] text-black text-sm font-bold hover:brightness-95 disabled:opacity-60">
            同步口径
          </button>
        </div>
        <div className="text-xs text-gray-500">
          台账商品：{data?.ledger_items ?? '-'} 件 · 在售口径：{data?.expected_on_sale || '未设置'} ·
          <span className={data?.ledger_consistent ? 'text-emerald-600 font-bold' : 'text-amber-600 font-bold'}>
            {data?.ledger_consistent ? ' 一致' : ' 未核对/不一致（停自动答价与库存）'}
          </span>
        </div>
      </div>
    </div>
  );
};

export default HealthStatus;
