import React, { useState } from 'react';
import { ChevronDown, ChevronRight, ShieldAlert, Wrench, CheckCircle2, XCircle } from 'lucide-react';
import type { ToolTraceEntry } from '../types';

interface Props {
  toolCalls: ToolTraceEntry[];
  safetyBlocks?: { tool: string; reason: string }[];
}

export const ToolTracePanel: React.FC<Props> = ({ toolCalls, safetyBlocks = [] }) => {
  const [open, setOpen] = useState(false);
  if (!toolCalls.length && !safetyBlocks.length) return null;

  return (
    <div className="mb-2 rounded-xl border border-slate-200 bg-slate-50/90 text-xs">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between px-3 py-2 text-left font-medium text-slate-600 hover:text-slate-900"
      >
        <span className="flex items-center gap-1.5">
          <Wrench className="h-3.5 w-3.5 text-brand-600" />
          MCP Tool Trace ({toolCalls.length} call{toolCalls.length === 1 ? '' : 's'})
          {safetyBlocks.length > 0 && (
            <span className="ml-1 inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
              <ShieldAlert className="h-3 w-3" />
              {safetyBlocks.length} blocked
            </span>
          )}
        </span>
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
      </button>

      {open && (
        <div className="space-y-2 border-t border-slate-200 px-3 py-2.5">
          {safetyBlocks.map((b, i) => (
            <div key={`blk-${i}`} className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-amber-900">
              <div className="flex items-center gap-1 font-semibold">
                <ShieldAlert className="h-3.5 w-3.5" />
                Guardrail blocked `{b.tool}`
              </div>
              <p className="mt-0.5 text-[11px] leading-relaxed">{b.reason}</p>
            </div>
          ))}

          {toolCalls.map((tc, i) => (
            <div key={`${tc.name}-${i}`} className="rounded-lg border border-slate-200 bg-white p-2">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1 font-mono font-semibold text-slate-800">
                  {tc.blocked_by_guardrail ? (
                    <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
                  ) : tc.is_error ? (
                    <XCircle className="h-3.5 w-3.5 text-rose-500" />
                  ) : (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  )}
                  {tc.name}
                </span>
                <span className="text-[11px] text-slate-500">{tc.is_error ? 'error' : 'ok'}</span>
              </div>
              <div className="mt-1 font-mono text-[10px] text-slate-500 break-all">
                args: {JSON.stringify(tc.arguments)}
              </div>
              <div className="mt-1 text-[11px] text-slate-700">{tc.summary}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

