import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Mic,
  MicOff,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  User,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { GenieSearchResults } from '../components/GenieSearchResults';
import { ToolTracePanel } from '../components/ToolTracePanel';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { api } from '../services/api';
import type { ChatMessage, OrderPreview, ToolTraceEntry } from '../types';

const SUGGESTIONS = [
  'Order something spicy under ₹300 that arrives in 30 minutes',
  'Find Jain-friendly dishes near me',
  'Show my cart and preview the order',
  'Track my last order',
];

const TOOL_STATUS_LABELS: Record<string, string> = {
  search_restaurants: 'Searching Restaurants...',
  get_menu: 'Fetching Menu...',
  add_to_cart: 'Updating Cart...',
  view_cart: 'Checking Cart...',
  preview_order: 'Previewing Order...',
  place_order: 'Placing Order...',
  track_order: 'Tracking Order...',
  cancel_order: 'Cancelling Order...',
};

const VOICE_LANGUAGES = [
  { code: 'en-IN', label: 'English (IN)' },
  { code: 'hi-IN', label: 'Hindi' },
  { code: 'te-IN', label: 'Telugu' },
  { code: 'ta-IN', label: 'Tamil' },
  { code: 'kn-IN', label: 'Kannada' },
  { code: 'ml-IN', label: 'Malayalam' },
  { code: 'mr-IN', label: 'Marathi' },
  { code: 'bn-IN', label: 'Bengali' },
  { code: 'gu-IN', label: 'Gujarati' },
  { code: 'es-ES', label: 'Spanish' },
  { code: 'fr-FR', label: 'French' },
];

function detectReplyLang(text: string, fallbackLang: string): string {
  if (/[\u0C00-\u0C7F]/.test(text)) return 'te-IN'; // Telugu
  if (/[\u0900-\u097F]/.test(text)) return 'hi-IN'; // Hindi / Marathi (Devanagari)
  if (/[\u0B80-\u0BFF]/.test(text)) return 'ta-IN'; // Tamil
  if (/[\u0C80-\u0CFF]/.test(text)) return 'kn-IN'; // Kannada
  if (/[\u0D00-\u0D7F]/.test(text)) return 'ml-IN'; // Malayalam
  if (/[\u0980-\u09FF]/.test(text)) return 'bn-IN'; // Bengali
  if (/[\u0A80-\u0AFF]/.test(text)) return 'gu-IN'; // Gujarati
  return fallbackLang;
}

function speakWithMatchedVoice(
  text: string,
  preferredLang: string,
  onVoiceMissing?: (msg: string | null) => void
): void {
  if (!('speechSynthesis' in window) || !text.trim()) return;
  const targetLang = detectReplyLang(text, preferredLang);
  const langPrefix = targetLang.split('-')[0].toLowerCase();
  const voices = window.speechSynthesis.getVoices();

  const exactVoice = voices.find((v) => v.lang.toLowerCase() === targetLang.toLowerCase());
  const prefixVoice = voices.find((v) => v.lang.toLowerCase().startsWith(langPrefix));
  const matchedVoice = exactVoice || prefixVoice || null;

  if (!matchedVoice && langPrefix !== 'en') {
    onVoiceMissing?.(
      `No ${targetLang} voice is installed in your browser/OS for spoken playback (text reply is still in your language).`
    );
  } else {
    onVoiceMissing?.(null);
  }

  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text.replace(/[*_`#]/g, ''));
  utterance.lang = targetLang;
  if (matchedVoice) {
    utterance.voice = matchedVoice;
  }
  window.speechSynthesis.speak(utterance);
}

interface SpeechRecognitionEventLike {
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      0: { transcript: string };
    };
  };
}

interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

interface Props {
  onOpenPreview: (preview: OrderPreview) => void;
  onOrderPlaced: (orderId: string) => void;
  onStreamingChange?: (busy: boolean) => void;
}

export const GenieChatPage: React.FC<Props> = ({ onOpenPreview, onOrderPlaced, onStreamingChange }) => {
  const { user } = useAuth();
  const { cart, refreshCart, setPreview } = useCart();

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [usualHint, setUsualHint] = useState<string | null>(null);
  const [listening, setListening] = useState(false);
  const [voiceReplyEnabled, setVoiceReplyEnabled] = useState(false);
  const [voiceLang, setVoiceLang] = useState('en-IN');
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const sendMessageRef = useRef<(rawText: string) => Promise<void>>(async () => undefined);

  useEffect(() => {
    onStreamingChange?.(sending);
  }, [sending, onStreamingChange]);

  useEffect(() => {
    if ('speechSynthesis' in window) {
      // Trigger async voice list loading in Chrome/Edge
      window.speechSynthesis.getVoices();
    }
    return () => {
      recognitionRef.current?.stop();
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  useEffect(() => {
    api
      .getPreferences()
      .then((prefs) => {
        if (prefs.has_history && prefs.favorite_restaurant) {
          setUsualHint(`Order my usual from ${prefs.favorite_restaurant.restaurant_name}`);
        }
      })
      .catch(() => {
        // ignore if no history
      });
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const sendMessage = async (rawText: string) => {
    const text = rawText.trim();
    if (!text || sending) return;
    setInput('');
    setSending(true);

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: 'user', content: text };
    const botId = `a-${Date.now()}`;
    const placeholder: ChatMessage = {
      id: botId,
      role: 'assistant',
      content: '',
      toolCalls: [],
      safetyBlocks: [],
      preview: null,
      isStreaming: true,
    };

    setMessages((prev) => [...prev, userMsg, placeholder]);

    const toolTraces: ToolTraceEntry[] = [];
    const safetyBlocks: { tool: string; reason: string }[] = [];
    let streamedText = '';
    let latestPreview: OrderPreview | null = null;

    const controller = new AbortController();
    abortRef.current = controller;

    const selectedLangLabel =
      VOICE_LANGUAGES.find((l) => l.code === voiceLang)?.label || 'English';

    try {
      await api.streamAgentChat(
        text,
        sessionId,
        (ev) => {
          if (ev.type === 'tool_call' && ev.name) {
            const label = TOOL_STATUS_LABELS[ev.name] || `Running ${ev.name}...`;
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, activeToolStatus: label } : m))
            );
          } else if (ev.type === 'tool_result' && ev.name) {
            toolTraces.push({
              name: ev.name,
              arguments: ev.arguments || {},
              is_error: Boolean(ev.is_error),
              summary: ev.summary || '',
              data: ev.data,
            });
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId ? { ...m, toolCalls: [...toolTraces], activeToolStatus: null } : m
              )
            );

            if (ev.name === 'place_order' && !ev.is_error && ev.data && typeof ev.data === 'object') {
              const orderId = (ev.data as { order_id?: string }).order_id;
              if (orderId) onOrderPlaced(orderId);
            }
            if (ev.name === 'add_to_cart' || ev.name === 'place_order' || ev.name === 'view_cart') {
              void refreshCart();
            }
          } else if (ev.type === 'safety_block' && ev.tool && ev.reason) {
            safetyBlocks.push({ tool: ev.tool, reason: ev.reason });
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, safetyBlocks: [...safetyBlocks] } : m))
            );
          } else if (ev.type === 'cart_preview' && ev.preview) {
            latestPreview = ev.preview;
            setPreview(ev.preview);
            void refreshCart();
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, preview: latestPreview } : m))
            );
          } else if (ev.type === 'text_delta' && ev.delta) {
            streamedText += ev.delta;
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, content: streamedText } : m))
            );
          } else if (ev.type === 'error' && ev.message) {
            streamedText = streamedText || ev.message;
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, content: streamedText } : m))
            );
          } else if (ev.type === 'done') {
            if (ev.session_id) setSessionId(ev.session_id);
            const finalReply = ev.reply || streamedText;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? {
                      ...m,
                      content: finalReply,
                      toolCalls: ev.tool_calls || toolTraces,
                      safetyBlocks: [...safetyBlocks],
                      preview: latestPreview,
                      metrics: ev.metrics,
                      isStreaming: false,
                      activeToolStatus: null,
                    }
                  : m
              )
            );
            if (voiceReplyEnabled && finalReply) {
              speakWithMatchedVoice(finalReply, voiceLang, setVoiceError);
            }
            void refreshCart();
          }
        },
        controller.signal,
        selectedLangLabel
      );
    } catch (err) {
      const isAborted = err instanceof DOMException && err.name === 'AbortError';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botId
            ? {
                ...m,
                content: isAborted
                  ? streamedText
                    ? `${streamedText}\n\n*(Stopped)*`
                    : 'Request stopped.'
                  : err instanceof Error
                  ? err.message
                  : 'Unable to reach Genie right now.',
                isStreaming: false,
              }
            : m
        )
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setSending(false);
    }
  };

  sendMessageRef.current = sendMessage;

  const toggleVoiceInput = () => {
    setVoiceError(null);
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setVoiceError('Voice ordering is not supported in this browser. Try Chrome or Edge.');
      return;
    }
    const recognition = new Ctor();
    recognition.lang = voiceLang;
    recognition.interimResults = true;
    recognition.continuous = false;

    let finalTranscript = '';
    recognition.onresult = (event) => {
      let interim = '';
      for (let i = 0; i < event.results.length; i += 1) {
        const res = event.results[i];
        if (res.isFinal) {
          finalTranscript += res[0].transcript;
        } else {
          interim += res[0].transcript;
        }
      }
      setInput((finalTranscript || interim).trim());
    };
    recognition.onerror = (event) => {
      if (event.error && event.error !== 'no-speech' && event.error !== 'aborted') {
        setVoiceError(`Microphone error: ${event.error}`);
      }
      setListening(false);
    };
    recognition.onend = () => {
      setListening(false);
      const spoken = finalTranscript.trim();
      if (spoken) {
        void sendMessageRef.current(spoken);
      }
    };

    recognitionRef.current = recognition;
    setListening(true);
    recognition.start();
  };

  const stopStreaming = () => {
    abortRef.current?.abort();
  };

  const resetChat = () => {
    recognitionRef.current?.stop();
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    abortRef.current?.abort();
    setMessages([]);
    setSessionId(null);
  };

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-orange-600 text-white shadow-sm">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-slate-900">Genie AI Assistant</h1>
            <p className="text-[11px] text-slate-500">
              Connected to Twiggy MCP Server • {user?.city} • {user?.diet.toUpperCase()}
              {user?.allergens.length ? ` • No ${user.allergens.join(', ')}` : ''}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={voiceLang}
            onChange={(e) => setVoiceLang(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-medium text-slate-600 focus:border-brand-500 focus:outline-none"
            title="Voice input & reply language"
            aria-label="Voice language"
          >
            {VOICE_LANGUAGES.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.label}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => {
              const next = !voiceReplyEnabled;
              setVoiceReplyEnabled(next);
              if (!next && 'speechSynthesis' in window) {
                window.speechSynthesis.cancel();
              }
            }}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              voiceReplyEnabled
                ? 'border-brand-200 bg-brand-50 text-brand-700'
                : 'border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
            title="Toggle spoken replies from Genie"
          >
            {voiceReplyEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
            Voice Reply
          </button>
          {messages.length > 0 && (
            <button
              type="button"
              onClick={resetChat}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              New Chat
            </button>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 scrollbar-thin">
        {messages.length === 0 ? (
          <div className="mx-auto max-w-xl py-10 text-center">
            <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-100 text-brand-600">
              <Sparkles className="h-7 w-7" />
            </div>
            <h2 className="text-xl font-bold text-slate-900">What are you craving today?</h2>
            <p className="mt-2 text-sm text-slate-500">
              Genie uses the exact same authenticated MCP tools to search, verify allergies, build
              your cart, preview totals, and confirm before ordering.
            </p>
            <div className="mt-6 grid gap-2 sm:grid-cols-2">
              {(usualHint ? [usualHint, ...SUGGESTIONS.slice(0, 3)] : SUGGESTIONS).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => void sendMessage(s)}
                  className="rounded-xl border border-slate-200 bg-white p-3 text-left text-xs font-medium text-slate-700 shadow-sm transition hover:border-brand-300 hover:bg-brand-50/50"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {msg.role === 'assistant' && (
                  <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand-100 text-brand-600">
                    <Sparkles className="h-4 w-4" />
                  </div>
                )}

                <div className={`max-w-[85%] ${msg.role === 'user' ? 'text-right' : 'flex-1'}`}>
                  {msg.role === 'assistant' && (
                    <ToolTracePanel
                      toolCalls={msg.toolCalls || []}
                      safetyBlocks={msg.safetyBlocks}
                    />
                  )}

                  {msg.role === 'assistant' && msg.isStreaming && msg.activeToolStatus && (
                    <div className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      {msg.activeToolStatus}
                    </div>
                  )}

                  <div
                    className={`inline-block rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap text-left ${
                      msg.role === 'user'
                        ? 'bg-brand-600 text-white shadow-sm'
                        : 'border border-slate-200 bg-white text-slate-800 shadow-sm'
                    }`}
                  >
                    {msg.content || (msg.isStreaming ? msg.activeToolStatus || 'Thinking via MCP tools...' : '')}
                  </div>

                  {msg.role === 'assistant' && msg.toolCalls && msg.toolCalls.length > 0 && (
                    <GenieSearchResults toolCalls={msg.toolCalls} />
                  )}

                  {msg.preview && (() => {
                    const previewStillValid =
                      Boolean(cart) &&
                      cart!.item_count > 0 &&
                      cart!.restaurant?.id === msg.preview.restaurant.id &&
                      cart!.total_amount === msg.preview.total_amount;
                    return (
                      <div className="mt-2.5 rounded-2xl border border-brand-200 bg-brand-50/60 p-4 text-left">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-bold text-brand-800">
                            {previewStillValid
                              ? `Order Preview Ready — ${msg.preview.restaurant.name}`
                              : `Preview Outdated — ${msg.preview.restaurant.name}`}
                          </span>
                          <span className="text-xs font-bold text-slate-900">
                            ₹{msg.preview.total_amount}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-slate-600">
                          {msg.preview.items.map((i) => `${i.quantity}× ${i.name}`).join(', ')} • ETA{' '}
                          {msg.preview.eta_minutes} min
                        </p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          Deliver to: {msg.preview.delivery_address} • Subtotal ₹{msg.preview.subtotal} + Delivery ₹
                          {msg.preview.delivery_fee}
                        </p>
                        {msg.preview.requires_high_value_confirm && (
                          <div className="mt-2 flex items-center gap-1.5 rounded-lg bg-amber-100 px-2.5 py-1.5 text-[11px] font-semibold text-amber-900">
                            <AlertTriangle className="h-3.5 w-3.5" />
                            Total exceeds ₹2,000 — explicit secondary confirmation required.
                          </div>
                        )}
                        {previewStillValid ? (
                          <button
                            type="button"
                            onClick={() => onOpenPreview(msg.preview!)}
                            className="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-brand-700"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Review & Confirm Order
                          </button>
                        ) : (
                          <p className="mt-2.5 text-[11px] font-medium text-amber-800">
                            Cart changed or order already placed — generate a new preview from your cart if needed.
                          </p>
                        )}
                      </div>
                    );
                  })()}

                  {msg.metrics && (
                    <div className="mt-1 text-[10px] text-slate-400">
                      {msg.metrics.latency_ms}ms • {msg.metrics.tool_calls} MCP call(s)
                      {msg.metrics.estimated_cost_usd > 0
                        ? ` • ~$${msg.metrics.estimated_cost_usd.toFixed(5)}`
                        : ''}
                    </div>
                  )}
                </div>

                {msg.role === 'user' && (
                  <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-200 text-slate-600">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))}
            <div ref={endRef} />
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void sendMessage(input);
        }}
        className="border-t border-slate-200 bg-white px-4 py-3 sm:px-6"
      >
        {voiceError && (
          <div className="mx-auto mb-2 max-w-3xl rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs text-rose-700">
            {voiceError}
          </div>
        )}
        <div className="mx-auto flex max-w-3xl items-center gap-2 rounded-2xl border border-slate-300 bg-slate-50 px-3 py-2 focus-within:border-brand-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-brand-100">
          <button
            type="button"
            onClick={toggleVoiceInput}
            disabled={sending}
            className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition disabled:opacity-50 ${
              listening
                ? 'animate-pulse bg-rose-600 text-white hover:bg-rose-700'
                : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-100'
            }`}
            title={listening ? 'Stop listening' : 'Order by voice'}
            aria-label={listening ? 'Stop listening' : 'Order by voice'}
          >
            {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
          </button>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              listening
                ? 'Listening... speak your order now'
                : "Ask Genie or click mic: 'Spicy veg dinner under ₹300, no peanuts'..."
            }
            className="flex-1 bg-transparent text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
          />
          {sending ? (
            <button
              type="button"
              onClick={stopStreaming}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-rose-600 px-3 text-xs font-semibold text-white transition hover:bg-rose-700"
              aria-label="Stop response"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:opacity-50"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          )}
        </div>
      </form>
    </div>
  );
};

