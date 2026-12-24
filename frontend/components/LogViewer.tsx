import React, { useCallback, useEffect, useState } from 'react';
import { getRuntimeLogs } from '../services/api';
import { TerminalSquare, RefreshCw, Download } from 'lucide-react';

const LogViewer: React.FC = () => {
  const [content, setContent] = useState('');
  const [file, setFile] = useState('');
  const [lineCount, setLineCount] = useState(200);
  const [level, setLevel] = useState('ALL');
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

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

  useEffect(() => {
    loadLogs();
    if (!autoRefresh) return;
    const timer = setInterval(loadLogs, 5000);
    return () => clearInterval(timer);
  }, [loadLogs, autoRefresh]);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex justify-between items-end flex-wrap gap-4">
        <div>
          <h2 className="text-3xl font-extrabold text-gray-900 flex items-center gap-3">
            <TerminalSquare className="w-8 h-8 text-[#FFE815]" /> 运行日志
          </h2>
          <p className="text-gray-500 mt-2 text-sm">扫码落库、消息监听、AI 调用与推送状态（Cookie / Token / Webhook 已脱敏）</p>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <select
            value={level}
            onChange={e => setLevel(e.target.value)}
            className="ios-input px-4 py-2.5 rounded-xl text-sm"
          >
            <option value="ALL">全部级别</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
          </select>
          <select
            value={lineCount}
            onChange={e => setLineCount(Number(e.target.value))}
            className="ios-input px-4 py-2.5 rounded-xl text-sm"
          >
            <option value={100}>最近 100 行</option>
            <option value={200}>最近 200 行</option>
            <option value={500}>最近 500 行</option>
            <option value={1000}>最近 1000 行</option>
          </select>
          <label className="flex items-center gap-2 text-sm text-gray-600 font-bold cursor-pointer">
            <input type="checkbox" checked={autoRefresh} onChange={e => setAutoRefresh(e.target.checked)} />
            自动刷新
          </label>
          <button
            onClick={loadLogs}
            disabled={loading}
            className="ios-btn-primary px-4 py-2.5 rounded-xl font-bold flex items-center gap-2 text-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> 刷新
          </button>
          <button
            onClick={() => {
              const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
              const url = URL.createObjectURL(blob);
              const a = document.createElement('a');
              a.href = url;
              a.download = file || 'xianyu_log.txt';
              a.click();
              URL.revokeObjectURL(url);
            }}
            className="px-4 py-2.5 rounded-xl font-bold bg-gray-900 text-white hover:bg-gray-800 flex items-center gap-2 text-sm"
          >
            <Download className="w-4 h-4" /> 下载
          </button>
        </div>
      </div>

      <div className="ios-card rounded-[2rem] p-4 bg-[#111827] overflow-hidden">
        <div className="flex items-center justify-between text-xs text-gray-400 px-3 py-2 border-b border-gray-700/60">
          <span>{file || '等待加载...'}</span>
          <span>服务端脱敏 · 仅本机可见</span>
        </div>
        {error && <div className="p-4 text-red-400 text-sm">{error}</div>}
        <pre className="p-3 text-xs leading-5 text-gray-100 overflow-auto max-h-[68vh] whitespace-pre-wrap break-all font-mono">
{content || '暂无日志'}
        </pre>
      </div>
    </div>
  );
};

export default LogViewer;
