import React, { useCallback, useEffect, useState } from 'react';
import { getRuntimeLogs, getBrowserRules, getBrowserEvents, addBrowserEvent } from '../services/api';
import { TerminalSquare, RefreshCw, Download, ClipboardList, BookOpen } from 'lucide-react';

type Tab = 'logs' | 'events' | 'rules';

const LogViewer: React.FC = () => {
  const [tab, setTab] = useState<Tab>('logs');
  const [content, setContent] = useState('');
  const [file, setFile] = useState('');
  const [lineCount, setLineCount] = useState(200);
  const [level, setLevel] = useState('ALL');
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [events, setEvents] = useState<any[]>([]);
  const [rules, setRules] = useState<any>(null);
  const [form, setForm] = useState({ buyer: '', item: '', action: '', note: '', handled_by: '小q' });
  const [saving, setSaving] = useState(false);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getRuntimeLogs(lineCount, level);
      setContent(res.content || '');
      setFile(res.file || '');
      setError('');
    } catch (e) {
      setError('加载日志失败：' + (e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [lineCount, level]);

  const loadEvents = useCallback(async () => {
    try {
      const res = await getBrowserEvents(100);
      setEvents(res.events || []);
      setError('');
    } catch (e) {
      setError('加载事件失败：' + (e as Error).message);
    }
  }, []);

  const loadRules = useCallback(async () => {
    try {
      setRules(await getBrowserRules());
      setError('');
    } catch (e) {
      setError('加载规则失败：' + (e as Error).message);
    }
  }, []);

  useEffect(() => {
    if (tab === 'logs') {
      loadLogs();
      if (!autoRefresh) return;
      const timer = setInterval(loadLogs, 5000);
      return () => clearInterval(timer);
    }
    if (tab === 'events') {
      loadEvents();
      if (!autoRefresh) return;
      const timer = setInterval(loadEvents, 10000);
      return () => clearInterval(timer);
    }
    if (tab === 'rules') loadRules();
  }, [tab, loadLogs, loadEvents, loadRules, autoRefresh]);

  const handleSubmitEvent = async () => {
    if (!form.buyer.trim() || !form.action.trim()) {
      alert('请填写买家昵称与处理动作');
      return;
    }
    setSaving(true);
    try {
      await addBrowserEvent(form);
      alert('事件已回写台账');
      setForm({ buyer: '', item: '', action: '', note: '', handled_by: '小q' });
      loadEvents();
      loadLogs();
    } catch (e) {
      alert('回写失败：' + (e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex justify-between items-end flex-wrap gap-4">
        <div>
          <h2 className="text-3xl font-extrabold text-gray-900 flex items-center gap-3">
            <TerminalSquare className="w-8 h-8 text-[#FFE815]" /> 运行日志与台账
          </h2>
          <p className="text-gray-500 mt-2 text-sm">浏览器接管模式：规则只读、事件回写；Cookie / Token / 卡密 / API Key 全部脱敏</p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => setTab('logs')} className={`px-4 py-2.5 rounded-xl text-sm font-bold flex items-center gap-2 ${tab === 'logs' ? 'bg-[#FFE815] text-black' : 'bg-gray-100 text-gray-600'}`}>
            <TerminalSquare className="w-4 h-4" /> 运行日志
          </button>
          <button onClick={() => setTab('events')} className={`px-4 py-2.5 rounded-xl text-sm font-bold flex items-center gap-2 ${tab === 'events' ? 'bg-[#FFE815] text-black' : 'bg-gray-100 text-gray-600'}`}>
            <ClipboardList className="w-4 h-4" /> 浏览器事件
          </button>
          <button onClick={() => setTab('rules')} className={`px-4 py-2.5 rounded-xl text-sm font-bold flex items-center gap-2 ${tab === 'rules' ? 'bg-[#FFE815] text-black' : 'bg-gray-100 text-gray-600'}`}>
            <BookOpen className="w-4 h-4" /> 只读规则
          </button>
        </div>
      </div>

      {error && <div className="ios-card p-4 text-sm text-red-600">{error}</div>}

      {tab === 'logs' && (
        <>
          <div className="flex items-center gap-3 flex-wrap">
            <select value={level} onChange={e => setLevel(e.target.value)} className="ios-input px-4 py-2.5 rounded-xl text-sm">
              <option value="ALL">全部级别</option>
              <option value="INFO">INFO</option>
              <option value="WARNING">WARNING</option>
              <option value="ERROR">ERROR</option>
            </select>
            <select value={lineCount} onChange={e => setLineCount(Number(e.target.value))} className="ios-input px-4 py-2.5 rounded-xl text-sm">
              <option value={100}>最近 100 行</option>
              <option value={200}>最近 200 行</option>
              <option value={500}>最近 500 行</option>
              <option value={1000}>最近 1000 行</option>
            </select>
            <label className="flex items-center gap-2 text-sm text-gray-600 font-bold cursor-pointer">
              <input type="checkbox" checked={autoRefresh} onChange={e => setAutoRefresh(e.target.checked)} /> 自动刷新
            </label>
            <button onClick={loadLogs} disabled={loading} className="ios-btn-primary px-4 py-2.5 rounded-xl font-bold flex items-center gap-2 text-sm disabled:opacity-50">
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> 刷新
            </button>
            <button onClick={() => {
              const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
              const url = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = url;
              a.download = file || 'xianyu_log.txt';
              a.click();
              URL.revokeObjectURL(url);
            }} className="px-4 py-2.5 rounded-xl font-bold bg-gray-900 text-white hover:bg-gray-800 flex items-center gap-2 text-sm">
              <Download className="w-4 h-4" /> 下载
            </button>
          </div>
          <div className="ios-card rounded-[2rem] p-4 bg-[#111827] overflow-hidden">
            <div className="flex items-center justify-between text-xs text-gray-400 px-3 py-2 border-b border-gray-700/60">
              <span>{file || '等待加载...'}</span>
              <span>服务端脱敏 · 仅本机可见</span>
            </div>
            <pre className="p-3 text-xs leading-5 text-gray-100 overflow-auto max-h-[68vh] whitespace-pre-wrap break-all font-mono">
{content || '暂无日志'}
            </pre>
          </div>
        </>
      )}

      {tab === 'events' && (
        <div className="space-y-6">
          <div className="ios-card rounded-[2rem] p-6 bg-white space-y-4">
            <h3 className="text-lg font-extrabold text-gray-900">回写一条处理事件</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <input className="ios-input px-4 py-3 rounded-xl" placeholder="买家昵称（必填）" value={form.buyer} onChange={e => setForm({ ...form, buyer: e.target.value })} />
              <input className="ios-input px-4 py-3 rounded-xl" placeholder="商品标题" value={form.item} onChange={e => setForm({ ...form, item: e.target.value })} />
              <input className="ios-input px-4 py-3 rounded-xl" placeholder="处理动作（必填，如：按规则回复/报价¥29.9/转小m）" value={form.action} onChange={e => setForm({ ...form, action: e.target.value })} />
              <input className="ios-input px-4 py-3 rounded-xl" placeholder="处理人（小q / 小m / 海哥）" value={form.handled_by} onChange={e => setForm({ ...form, handled_by: e.target.value })} />
            </div>
            <input className="w-full ios-input px-4 py-3 rounded-xl" placeholder="备注（报价、定制需求、后续动作等）" value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} />
            <div className="flex justify-end gap-3">
              <button onClick={loadEvents} className="px-5 py-2.5 rounded-xl bg-gray-100 text-gray-700 font-bold flex items-center gap-2"><RefreshCw className="w-4 h-4" /> 刷新台账</button>
              <button onClick={handleSubmitEvent} disabled={saving} className="ios-btn-primary px-6 py-2.5 rounded-xl font-bold disabled:opacity-50">{saving ? '保存中...' : '回写事件'}</button>
            </div>
          </div>

          <div className="ios-card rounded-[2rem] p-6 bg-white">
            <h3 className="text-lg font-extrabold text-gray-900 mb-4">最近事件（{events.length} 条）</h3>
            {events.length === 0 ? <p className="text-sm text-gray-400">暂无事件回写记录</p> : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="text-xs text-gray-500 border-b">
                    <tr><th className="py-2 pr-4">时间</th><th>买家</th><th>商品</th><th>处理动作</th><th>处理人</th><th>备注</th></tr>
                  </thead>
                  <tbody>
                    {events.map(ev => (
                      <tr key={ev.id} className="border-b border-gray-100">
                        <td className="py-2 pr-4 text-xs text-gray-500 whitespace-nowrap">{ev.created_at}</td>
                        <td className="font-bold">{ev.buyer}</td>
                        <td>{ev.item || '-'}</td>
                        <td>{ev.action}</td>
                        <td>{ev.handled_by}</td>
                        <td className="text-gray-500">{ev.note || '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'rules' && rules && (
        <div className="space-y-5">
          <div className="ios-card rounded-[2rem] p-6 bg-white">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-extrabold text-gray-900">浏览器接管模式状态</h3>
              <span className={`px-3 py-1 rounded-lg text-xs font-bold ${rules.browser_mode ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                {rules.browser_mode ? '已开启（Token WebSocket 停用）' : '未开启'}
              </span>
            </div>
            <p className="text-xs text-gray-500 mt-2">{rules.security}</p>
            {rules.scripts_version && <p className="text-xs font-bold text-gray-700 mt-2">话术库版本：{rules.scripts_version}</p>}
            {rules.price_floor && (
              <div className="mt-4 p-4 bg-yellow-50 rounded-xl text-sm">
                <div className="font-bold text-gray-900 mb-1">报价与底线</div>
                <div>作图报价 ¥{rules.price_floor['作图报价']} · 底线 ¥{rules.price_floor['作图底线']}（{rules.price_floor['作图底线说明']}） · 小改 ¥{rules.price_floor['小改']} 起 · 新模板 ¥{rules.price_floor['新做模板']} 起 · 复杂 ¥{rules.price_floor['复杂闭环']} 起 · 数字产品标价即底线</div>
                <div className="text-xs text-gray-600 mt-1">{rules.price_floor.note}</div>
              </div>
            )}
            <p className="text-xs text-gray-500 mt-3">{rules.delivery_policy}</p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="ios-card rounded-[2rem] p-6 bg-white">
              <h3 className="font-extrabold text-gray-900 mb-3">发货规则（{rules.delivery_rules?.length || 0}）</h3>
              {(rules.delivery_rules || []).map((r: any) => (
                <div key={r.id} className="py-1.5 text-sm border-b border-gray-100">
                  <span className="font-bold">{r.keyword}</span> → {r.card_name || `#${r.card_id}`} ×{r.delivery_count} {r.enabled ? '' : '（停用）'}
                </div>
              ))}
              {!rules.delivery_rules?.length && <p className="text-xs text-gray-400">无发货规则</p>}
            </div>
            <div className="ios-card rounded-[2rem] p-6 bg-white">
              <h3 className="font-extrabold text-gray-900 mb-3">关键词回复（{rules.reply_rules?.length || 0}）</h3>
              {(rules.reply_rules || []).map((r: any, i: number) => (
                <div key={i} className="py-1.5 text-sm border-b border-gray-100">
                  <span className="font-bold">{r.keyword}</span>：{r.reply}
                </div>
              ))}
              {!rules.reply_rules?.length && <p className="text-xs text-gray-400">无关键词回复</p>}
            </div>
            <div className="ios-card rounded-[2rem] p-6 bg-white">
              <h3 className="font-extrabold text-gray-900 mb-3">默认回复（{rules.default_replies?.length || 0}）</h3>
              {(rules.default_replies || []).map((r: any, i: number) => (
                <div key={i} className="py-1.5 text-sm border-b border-gray-100">{r.reply_content}</div>
              ))}
              {!rules.default_replies?.length && <p className="text-xs text-gray-400">无默认回复</p>}
            </div>
            <div className="ios-card rounded-[2rem] p-6 bg-white">
              <h3 className="font-extrabold text-gray-900 mb-3">AI 客服提示词（{rules.ai_prompts?.length || 0}）</h3>
              {(rules.ai_prompts || []).map((r: any, i: number) => (
                <div key={i} className="py-2 text-sm border-b border-gray-100">
                  <div className="font-bold">账号 {r.cookie_id} · {r.ai_enabled ? 'AI 开' : 'AI 关'} · {r.model_name}</div>
                  <div className="text-xs text-gray-600 mt-1 whitespace-pre-wrap">{r.custom_prompts || '（使用默认提示词）'}</div>
                </div>
              ))}
              {!rules.ai_prompts?.length && <p className="text-xs text-gray-400">无 AI 设置</p>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default LogViewer;
