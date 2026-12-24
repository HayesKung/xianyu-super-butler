import React, { useCallback, useEffect, useState } from 'react';
import { ClipboardList, RefreshCw, Send, ShieldCheck } from 'lucide-react';
import { getBrowserEvents, addBrowserEvent } from '../services/api';

const EVENT_TYPES = ['咨询', '订单', '定制', '退款', '投诉', '发货', '复盘'] as const;
type EventType = typeof EVENT_TYPES[number];

const CustomerEvents: React.FC = () => {
  const [form, setForm] = useState({
    event_type: '咨询' as EventType,
    buyer: '',
    item: '',
    content: '',
    result: '',
  });
  const [saving, setSaving] = useState(false);
  const [filterType, setFilterType] = useState<string>('ALL');
  const [events, setEvents] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const loadEvents = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getBrowserEvents(100, filterType);
      setEvents(res.events || []);
      setError('');
    } catch (e) {
      setError('加载事件失败：' + (e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [filterType]);

  useEffect(() => {
    loadEvents();
  }, [loadEvents]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.buyer.trim() || !form.content.trim()) {
      setMessage('请填写买家昵称与事件内容');
      return;
    }
    setSaving(true);
    setNotice('');
    setError('');
    try {
      await addBrowserEvent({
        event_type: form.event_type,
        buyer: form.buyer.trim(),
        item: form.item.trim(),
        content: form.content.trim(),
        result: form.result.trim(),
        action: form.event_type,
        note: form.result.trim(),
        handled_by: '小q',
      });
      setForm({ event_type: '咨询', buyer: '', item: '', content: '', result: '' });
      setNotice('事件已写入台账，可在列表与运行日志 [browser_event] 中查看');
      await loadEvents();
    } catch (err) {
      setError('提交失败：' + (err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex justify-between items-end flex-wrap gap-4">
        <div>
          <h2 className="text-3xl font-extrabold text-gray-900 flex items-center gap-3">
            <ClipboardList className="w-8 h-8 text-[#FFE815]" /> 客服事件
          </h2>
          <p className="text-gray-500 mt-2 text-sm">
            本机回环 + 页面令牌校验，提交后同步写入事件台账与运行日志 [browser_event]
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs font-bold text-green-700 bg-green-50 px-3 py-2 rounded-xl">
          <ShieldCheck className="w-4 h-4" /> 来源校验已启用
        </div>
      </div>

      {notice && <div className="ios-card p-4 text-sm font-bold text-green-700">{notice}</div>}
      {error && <div className="ios-card p-4 text-sm font-bold text-red-600">{error}</div>}

      <form onSubmit={handleSubmit} className="ios-card rounded-[2rem] p-6 bg-white space-y-4">
        <h3 className="text-lg font-extrabold text-gray-900">录入一条客服事件</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <select
            value={form.event_type}
            onChange={e => setForm({ ...form, event_type: e.target.value as EventType })}
            className="ios-input px-4 py-3 rounded-xl"
            aria-label="事件类型"
          >
            {EVENT_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
          <input
            className="ios-input px-4 py-3 rounded-xl"
            placeholder="买家昵称（必填）"
            value={form.buyer}
            onChange={e => setForm({ ...form, buyer: e.target.value })}
          />
          <input
            className="ios-input px-4 py-3 rounded-xl"
            placeholder="商品（可选）"
            value={form.item}
            onChange={e => setForm({ ...form, item: e.target.value })}
          />
        </div>
        <textarea
          className="w-full ios-input px-4 py-3 rounded-xl min-h-[84px]"
          placeholder="事件内容（必填：买家咨询、订单诉求、定制需求等）"
          value={form.content}
          onChange={e => setForm({ ...form, content: e.target.value })}
        />
        <textarea
          className="w-full ios-input px-4 py-3 rounded-xl min-h-[72px]"
          placeholder="处理结果（可选：按规则回复、报价、转小m、已发货等）"
          value={form.result}
          onChange={e => setForm({ ...form, result: e.target.value })}
        />
        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="ios-btn-primary px-6 py-2.5 rounded-xl font-bold flex items-center gap-2 disabled:opacity-50"
          >
            <Send className="w-4 h-4" /> {saving ? '提交中...' : '提交事件'}
          </button>
        </div>
      </form>

      <div className="ios-card rounded-[2rem] p-6 bg-white">
        <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
          <h3 className="text-lg font-extrabold text-gray-900">事件列表（最近 {events.length} 条 · 按时间倒序）</h3>
          <div className="flex items-center gap-2">
            <select
              value={filterType}
              onChange={e => setFilterType(e.target.value)}
              className="ios-input px-4 py-2 rounded-xl text-sm"
              aria-label="按类型筛选"
            >
              <option value="ALL">全部类型</option>
              {EVENT_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
            <button
              onClick={loadEvents}
              disabled={loading}
              className="px-4 py-2 rounded-xl bg-gray-100 text-gray-700 font-bold flex items-center gap-2 text-sm disabled:opacity-50"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> 刷新
            </button>
          </div>
        </div>
        {events.length === 0 ? (
          <p className="text-sm text-gray-400">暂无事件记录</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-gray-500 border-b">
                <tr>
                  <th className="py-2 pr-4">时间</th>
                  <th>类型</th>
                  <th>买家</th>
                  <th>商品</th>
                  <th>内容</th>
                  <th>处理结果</th>
                  <th>处理人</th>
                </tr>
              </thead>
              <tbody>
                {events.map(ev => (
                  <tr key={ev.id} className="border-b border-gray-100 align-top">
                    <td className="py-2 pr-4 text-xs text-gray-500 whitespace-nowrap">{ev.created_at}</td>
                    <td className="font-bold whitespace-nowrap">{ev.event_type || '咨询'}</td>
                    <td className="font-bold whitespace-nowrap">{ev.buyer}</td>
                    <td>{ev.item || '-'}</td>
                    <td className="max-w-xs break-words">{ev.content || ev.action || '-'}</td>
                    <td className="max-w-xs break-words text-gray-600">{ev.result || ev.note || '-'}</td>
                    <td className="whitespace-nowrap">{ev.handled_by}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default CustomerEvents;
