import { Alert, AlertDescription, AlertTitle } from "@usalyt/ui/alert";
import { Badge } from "@usalyt/ui/badge";
import { Button } from "@usalyt/ui/button";
import { ScrollArea } from "@usalyt/ui/scroll-area";
import { Spinner } from "@usalyt/ui/spinner";
import { Switch } from "@usalyt/ui/switch";
import { Textarea } from "@usalyt/ui/textarea";
import { toast } from "@usalyt/ui/sonner";
import {
  Accessibility,
  Check,
  CloudRain,
  ImagePlus,
  MapPin,
  Play,
  Send,
  ShieldAlert,
  Square,
  X,
} from "lucide-react";
import { type ChangeEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { RichText } from "@/components/RichText";
import { QUICK_PROMPT_CHIPS, type QuickPromptChip } from "@/data/presets";
import { getPoiTypeLabel } from "@/lib/format";
import { useSessionStore } from "@/store/useSessionStore";

const ALLOWED_IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);
const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

export function ChatPanel() {
  const messages = useSessionStore((s) => s.messages);
  const isStreaming = useSessionStore((s) => s.isStreaming);
  const wheelchairMode = useSessionStore((s) => s.wheelchairMode);
  const rainMode = useSessionStore((s) => s.rainMode);
  const pendingDisambiguation = useSessionStore((s) => s.pendingDisambiguation);
  const health = useSessionStore((s) => s.health);
  const healthStatus = useSessionStore((s) => s.healthStatus);
  const isComparing = useSessionStore((s) => s.isComparing);

  const sendMessage = useSessionStore((s) => s.sendMessage);
  const abortStream = useSessionStore((s) => s.abortStream);
  const setWheelchairMode = useSessionStore((s) => s.setWheelchairMode);
  const setRainMode = useSessionStore((s) => s.setRainMode);
  const runComparePreset = useSessionStore((s) => s.runComparePreset);
  const openPoiDrawer = useSessionStore((s) => s.openPoiDrawer);

  const [draft, setDraft] = useState("");
  const [attachedFile, setAttachedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const previewUrlRef = useRef<string | null>(null);

  const lastMessageContent = messages.at(-1)?.content ?? "";
  const scrollSignal = messages.length + lastMessageContent.length + pendingDisambiguation.length;

  useEffect(() => {
    if (scrollSignal > 0) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [scrollSignal]);

  useEffect(() => {
    previewUrlRef.current = previewUrl;
  }, [previewUrl]);

  // Revoke only an unsubmitted draft preview when the panel unmounts;
  // submitted URLs transfer ownership to useSessionStore (revoked on resetSession).
  useEffect(() => {
    return () => {
      if (previewUrlRef.current?.startsWith("blob:")) {
        URL.revokeObjectURL(previewUrlRef.current);
      }
    };
  }, []);

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    if (!ALLOWED_IMAGE_TYPES.has(file.type.toLowerCase())) {
      toast.error("Formato de imagen no soportado. Selecciona un archivo PNG, JPEG o WebP.");
      return;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      toast.error("La imagen supera el límite máximo permitido de 5 MB.");
      return;
    }

    if (previewUrl?.startsWith("blob:")) {
      URL.revokeObjectURL(previewUrl);
    }
    setAttachedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const clearAttachment = (revoke = true) => {
    if (revoke && previewUrl?.startsWith("blob:")) {
      URL.revokeObjectURL(previewUrl);
    }
    previewUrlRef.current = null;
    setAttachedFile(null);
    setPreviewUrl(null);
  };

  const handleSubmit = () => {
    if (isStreaming) return;
    if (!draft.trim() && !attachedFile) return;

    const messageToSend = draft;
    const fileToSend = attachedFile;
    const urlForHistory = previewUrl ?? undefined;

    setDraft("");
    clearAttachment(false);

    void sendMessage({
      message: messageToSend,
      imageFile: fileToSend,
      imagePreviewUrl: urlForHistory,
    });
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleQuickChip = (chip: QuickPromptChip) => {
    if (isStreaming) return;
    void sendMessage({
      message: chip.prompt,
      overrideWheelchair: chip.wheelchair,
      overrideRain: chip.rain,
    });
  };

  const handleDisambiguationSelect = (poiId: string, name: string) => {
    if (isStreaming) return;
    void sendMessage({
      message: `Me refiero a ${name} (${poiId}). Por favor tómalo en cuenta.`,
    });
  };

  const showNoKeyHint = healthStatus === "online" && health && !health.llm_ready;

  return (
    <section
      aria-label="Asistente conversacional"
      className="flex h-full min-h-0 flex-col bg-heritage-parchment"
    >
      <div className="flex items-center justify-between border-b border-border bg-white/75 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold text-heritage-ink">Guía patrimonial</span>
          <span className="text-[12px] text-heritage-muted">
            Normativa, lugares, placas y reservas
          </span>
        </div>
        {(wheelchairMode || rainMode) && (
          <div className="flex items-center gap-1">
            {wheelchairMode && (
              <Badge variant="cobalt" className="text-[11px]">
                Accesible
              </Badge>
            )}
            {rainMode && (
              <Badge variant="signal-teal" className="text-[11px]">
                Bajo techo
              </Badge>
            )}
          </div>
        )}
      </div>

      <ScrollArea className="min-h-0 flex-1">
        <div className="flex flex-col gap-4 px-4 py-4">
          {showNoKeyHint && messages.length === 0 && (
            <Alert variant="warning" className="border-colonial-ochre/30 bg-colonial-ochre-soft">
              <AlertTitle className="text-[13px] text-heritage-ink">
                Modo determinista activo (sin GOOGLE_API_KEY)
              </AlertTitle>
              <AlertDescription className="mt-1 space-y-2 text-[12.5px] text-heritage-muted">
                <p>
                  El chat conversacional requiere configurar{" "}
                  <code className="rounded bg-white/80 px-1 py-0.5 text-[11.5px] text-heritage-ink">
                    GOOGLE_API_KEY
                  </code>{" "}
                  en <code className="rounded bg-white/80 px-1 py-0.5 text-[11.5px]">.env</code>.
                  Puedes ejecutar las simulaciones OPTW, ver el mapa interactivo y exportar Folium
                  de inmediato.
                </p>
                <Button
                  size="sm"
                  onClick={() => void runComparePreset("wednesday-classic")}
                  disabled={isComparing}
                  className="gap-1.5 text-[12px]"
                >
                  <Play className="h-3.5 w-3.5" />
                  Simular escenario demo (sin API key)
                </Button>
              </AlertDescription>
            </Alert>
          )}

          {messages.length === 0 ? (
            <div className="space-y-5 pt-2">
              <div className="space-y-2">
                <h2 className="font-display text-[24px] font-medium leading-[1.2] text-heritage-ink">
                  Planifica tu recorrido por el Centro Histórico
                </h2>
                <p className="max-w-[52ch] text-[13.5px] leading-relaxed text-heritage-muted">
                  Describe tus intereses, horario y punto de partida, consulta normativa oficial o
                  adjunta la fotografía de una placa patrimonial para incorporarla al itinerario.
                </p>
              </div>

              <div className="space-y-2">
                <p className="text-[12px] font-medium text-heritage-muted">
                  Consultas de prueba y escenarios de control
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_PROMPT_CHIPS.map((chip) => (
                    <button
                      key={chip.id}
                      type="button"
                      disabled={isStreaming}
                      onClick={() => handleQuickChip(chip)}
                      className="inline-flex cursor-pointer items-center rounded-md border border-border bg-white px-2.5 py-1.5 text-left text-[12px] font-medium text-heritage-ink transition-colors hover:border-colonial-cobalt/50 hover:bg-colonial-cobalt-soft/60 hover:text-colonial-cobalt disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {chip.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <article
                  key={msg.id}
                  className={`flex flex-col gap-1.5 ${isUser ? "items-end" : "items-start"}`}
                >
                  <div className="flex items-center gap-2 px-0.5 text-[11px] text-heritage-muted">
                    <span className="font-medium text-heritage-ink/80">
                      {isUser ? "Visitante" : "Guía patrimonial"}
                    </span>
                    <span className="tabular-nums">{msg.timestamp}</span>
                    {msg.guardrail && (
                      <Badge variant="outline" className="gap-1 text-[10.5px]">
                        <ShieldAlert className="h-3 w-3 text-colonial-ochre" />
                        Protección activa
                      </Badge>
                    )}
                  </div>

                  {!isUser && msg.toolsUsed && msg.toolsUsed.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {msg.toolsUsed.map((t) => (
                        <span
                          key={t.tool}
                          className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11.5px] ${
                            t.status === "running"
                              ? "border-colonial-cobalt/35 bg-colonial-cobalt-soft text-colonial-cobalt"
                              : "border-border bg-white text-heritage-muted"
                          }`}
                        >
                          {t.status === "running" ? (
                            <Spinner size="sm" variant="primary" className="h-3 w-3" />
                          ) : (
                            <Check className="h-3 w-3 text-pulse-green" />
                          )}
                          <span>{t.label}</span>
                        </span>
                      ))}
                    </div>
                  )}

                  <div
                    className={`max-w-[92%] rounded-lg px-3.5 py-2.5 ${
                      isUser
                        ? "bg-colonial-cobalt text-white"
                        : msg.errorCode
                          ? "border border-colonial-ochre/35 bg-colonial-ochre-soft text-heritage-ink"
                          : "border border-border bg-white text-heritage-ink"
                    }`}
                  >
                    {msg.imagePreviewUrl && (
                      <div className="mb-2 overflow-hidden rounded-md border border-white/20">
                        <img
                          src={msg.imagePreviewUrl}
                          alt={msg.imageName ?? "Imagen adjunta"}
                          className="max-h-40 w-auto object-cover"
                        />
                        {msg.imageName && (
                          <div className="bg-black/20 px-2 py-0.5 text-[11px] text-white/90">
                            {msg.imageName}
                          </div>
                        )}
                      </div>
                    )}

                    {isUser ? (
                      <p className="whitespace-pre-wrap break-words text-[13.5px] leading-relaxed">
                        {msg.content}
                      </p>
                    ) : msg.content ? (
                      <RichText text={msg.content} />
                    ) : msg.isStreaming ? (
                      <div className="flex items-center gap-2 text-[12.5px] text-heritage-muted">
                        <Spinner size="sm" variant="primary" />
                        <span>Elaborando respuesta...</span>
                      </div>
                    ) : null}

                    {msg.errorCode === "missing_api_key" && (
                      <div className="mt-2.5 border-t border-colonial-ochre/20 pt-2.5">
                        <Button
                          size="sm"
                          onClick={() => void runComparePreset("wednesday-classic")}
                          disabled={isComparing}
                          className="gap-1.5 text-[12px]"
                        >
                          <Play className="h-3.5 w-3.5" />
                          Simular escenario demo (sin API key)
                        </Button>
                      </div>
                    )}
                  </div>
                </article>
              );
            })
          )}

          {pendingDisambiguation.length > 0 && !isStreaming && (
            <div className="rounded-lg border border-colonial-cobalt/30 bg-colonial-cobalt-soft/50 p-3">
              <p className="mb-2 text-[12.5px] font-semibold text-colonial-cobalt">
                Selecciona el lugar exacto al que te refieres
              </p>
              <div className="flex flex-col gap-1.5">
                {pendingDisambiguation.map((opt) => (
                  <div
                    key={opt.id}
                    className="flex items-center justify-between gap-2 rounded-md border border-border bg-white px-2.5 py-2"
                  >
                    <button
                      type="button"
                      onClick={() => handleDisambiguationSelect(opt.id, opt.nombre)}
                      className="min-w-0 flex-1 cursor-pointer text-left"
                    >
                      <div className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 shrink-0 text-colonial-cobalt" />
                        <span className="truncate text-[12.5px] font-medium text-heritage-ink hover:text-colonial-cobalt">
                          {opt.nombre}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate pl-5 text-[11px] text-heritage-muted">
                        {opt.id} · {getPoiTypeLabel(opt.poi_type)}
                        {opt.similitud ? ` · afinidad ${opt.similitud.toFixed(2)}` : ""}
                      </p>
                    </button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => void openPoiDrawer(opt.id)}
                      className="h-7 shrink-0 px-2 text-[11.5px]"
                    >
                      Ficha
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </ScrollArea>

      <div className="shrink-0 border-t border-border bg-white p-3">
        {messages.length > 0 && (
          <div className="mb-2 flex gap-1.5 overflow-x-auto pb-1">
            {QUICK_PROMPT_CHIPS.slice(0, 5).map((chip) => (
              <button
                key={chip.id}
                type="button"
                disabled={isStreaming}
                onClick={() => handleQuickChip(chip)}
                className="shrink-0 cursor-pointer rounded border border-border bg-heritage-parchment px-2 py-1 text-[11px] font-medium text-heritage-muted transition-colors hover:border-colonial-cobalt/40 hover:text-colonial-cobalt disabled:opacity-50"
              >
                {chip.label}
              </button>
            ))}
          </div>
        )}

        {previewUrl && attachedFile && (
          <div className="mb-2 flex items-center gap-2.5 rounded-md border border-border bg-heritage-parchment p-2">
            <img
              src={previewUrl}
              alt={attachedFile.name}
              className="h-12 w-12 rounded object-cover"
            />
            <div className="min-w-0 flex-1">
              <p className="truncate text-[12px] font-medium text-heritage-ink">
                {attachedFile.name}
              </p>
              <p className="tabular-nums text-[11px] text-heritage-muted">
                {(attachedFile.size / 1024).toFixed(0)} KB · lista para análisis visual
              </p>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Quitar imagen adjunta"
              onClick={() => clearAttachment(true)}
              className="h-7 w-7 shrink-0"
            >
              <X className="h-3.5 w-3.5" />
            </Button>
          </div>
        )}

        <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[12px] text-heritage-ink">
          <div className="inline-flex items-center gap-2">
            <Switch
              id="switch-wheelchair"
              checked={wheelchairMode}
              onCheckedChange={(checked) => setWheelchairMode(checked)}
              aria-label="Activar modo silla de ruedas"
            />
            <label
              htmlFor="switch-wheelchair"
              className="inline-flex cursor-pointer items-center gap-1 font-medium"
            >
              <Accessibility className="h-3.5 w-3.5 text-colonial-cobalt" />
              Silla de ruedas
            </label>
          </div>

          <div className="inline-flex items-center gap-2">
            <Switch
              id="switch-rain"
              checked={rainMode}
              onCheckedChange={(checked) => setRainMode(checked)}
              aria-label="Activar modo lluvia"
            />
            <label
              htmlFor="switch-rain"
              className="inline-flex cursor-pointer items-center gap-1 font-medium"
            >
              <CloudRain className="h-3.5 w-3.5 text-signal-teal" />
              Lluvia
            </label>
          </div>
        </div>

        <div className="flex items-end gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            onChange={handleFileChange}
            className="hidden"
            aria-label="Adjuntar fotografía de placa patrimonial"
          />

          <Button
            type="button"
            variant="outline"
            size="icon"
            disabled={isStreaming}
            onClick={() => fileInputRef.current?.click()}
            title="Adjuntar foto de placa (PNG, JPEG o WebP, máx. 5 MB)"
            aria-label="Adjuntar fotografía de placa"
            className="h-10 w-10 shrink-0"
          >
            <ImagePlus className="h-4 w-4" />
          </Button>

          <Textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            resize="none"
            rows={2}
            placeholder="Escribe tu consulta o pide un itinerario por Quito..."
            className="min-h-[42px] max-h-28 flex-1 text-[13.5px]"
            aria-label="Mensaje para el guía patrimonial"
          />

          {isStreaming ? (
            <Button
              type="button"
              variant="destructive"
              size="icon"
              onClick={abortStream}
              aria-label="Detener respuesta"
              className="h-10 w-10 shrink-0"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
            </Button>
          ) : (
            <Button
              type="button"
              size="icon"
              disabled={!draft.trim() && !attachedFile}
              onClick={handleSubmit}
              aria-label="Enviar mensaje"
              className="h-10 w-10 shrink-0"
            >
              <Send className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>
    </section>
  );
}
