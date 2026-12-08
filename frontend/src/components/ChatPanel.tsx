import { Alert, AlertDescription, AlertTitle } from "@usalyt/ui/alert";
import { Badge } from "@usalyt/ui/badge";
import { Button } from "@usalyt/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@usalyt/ui/card";
import { CopyButton } from "@usalyt/ui/copy-button";
import { Label } from "@usalyt/ui/label";
import { ScrollArea } from "@usalyt/ui/scroll-area";
import { Separator } from "@usalyt/ui/separator";
import { toast } from "@usalyt/ui/sonner";
import { Spinner } from "@usalyt/ui/spinner";
import { Switch } from "@usalyt/ui/switch";
import { Textarea } from "@usalyt/ui/textarea";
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
      className="flex h-full min-h-0 flex-col bg-background"
    >
      <div className="flex items-center justify-between border-b border-border bg-card px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold text-foreground">Guía patrimonial</span>
          <span className="text-xs text-muted-foreground">
            Normativa, lugares, placas y reservas
          </span>
        </div>
        {(wheelchairMode || rainMode) && (
          <div className="flex items-center gap-1">
            {wheelchairMode && <Badge variant="cobalt">Accesible</Badge>}
            {rainMode && <Badge variant="signal-teal">Bajo techo</Badge>}
          </div>
        )}
      </div>

      <ScrollArea className="min-h-0 flex-1">
        <div className="flex flex-col gap-4 px-4 py-4">
          {showNoKeyHint && messages.length === 0 && (
            <Alert variant="warning">
              <AlertTitle>Modo determinista activo (sin GOOGLE_API_KEY)</AlertTitle>
              <AlertDescription className="mt-1 space-y-2">
                <p>
                  El chat conversacional requiere configurar{" "}
                  <code className="rounded bg-muted px-1 py-0.5 font-mono text-xs">
                    GOOGLE_API_KEY
                  </code>{" "}
                  en <code className="rounded bg-muted px-1 py-0.5 font-mono text-xs">.env</code>.
                  Puedes ejecutar las simulaciones OPTW, ver el mapa interactivo y exportar Folium
                  de inmediato.
                </p>
                <Button
                  size="sm"
                  onClick={() => void runComparePreset("wednesday-classic")}
                  disabled={isComparing}
                  className="gap-1.5"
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
                <h2 className="text-xl font-semibold tracking-tight text-foreground">
                  Planifica tu recorrido por el Centro Histórico
                </h2>
                <p className="max-w-[52ch] text-[13.5px] leading-relaxed text-muted-foreground">
                  Describe tus intereses, horario y punto de partida, consulta normativa oficial o
                  adjunta la fotografía de una placa patrimonial para incorporarla al itinerario.
                </p>
              </div>

              <div className="space-y-2">
                <p className="text-xs font-medium text-muted-foreground">
                  Consultas de prueba y escenarios de control
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_PROMPT_CHIPS.map((chip) => (
                    <Button
                      key={chip.id}
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isStreaming}
                      onClick={() => handleQuickChip(chip)}
                      className="h-auto whitespace-normal py-1.5 text-left text-xs"
                    >
                      {chip.label}
                    </Button>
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
                  <div className="flex items-center gap-2 px-0.5 text-[11px] text-muted-foreground">
                    <span className="font-medium text-foreground">
                      {isUser ? "Visitante" : "Guía patrimonial"}
                    </span>
                    <span className="tabular-nums">{msg.timestamp}</span>
                    {msg.guardrail && (
                      <Badge variant="outline" className="gap-1">
                        <ShieldAlert className="h-3 w-3 text-amber-signal" />
                        Protección activa
                      </Badge>
                    )}
                    {!isUser && !msg.isStreaming && msg.content && (
                      <CopyButton
                        value={msg.content}
                        variant="ghost"
                        size="icon"
                        className="h-5 w-5"
                        aria-label="Copiar respuesta"
                      />
                    )}
                  </div>

                  {!isUser && msg.toolsUsed && msg.toolsUsed.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {msg.toolsUsed.map((t) => (
                        <Badge
                          key={t.tool}
                          variant={t.status === "running" ? "secondary" : "outline"}
                          className="gap-1.5 py-0.5 font-normal"
                        >
                          {t.status === "running" ? (
                            <Spinner size="sm" variant="primary" className="h-3 w-3" />
                          ) : (
                            <Check className="h-3 w-3 text-pulse-green" />
                          )}
                          <span>{t.label}</span>
                        </Badge>
                      ))}
                    </div>
                  )}

                  {isUser ? (
                    <div className="max-w-[92%] rounded-lg bg-primary px-3.5 py-2.5 text-primary-foreground shadow-sm">
                      {msg.imagePreviewUrl && (
                        <div className="mb-2 overflow-hidden rounded-md border border-primary-foreground/20">
                          <img
                            src={msg.imagePreviewUrl}
                            alt={msg.imageName ?? "Imagen adjunta"}
                            className="max-h-40 w-auto object-cover"
                          />
                          {msg.imageName && (
                            <div className="bg-black/25 px-2 py-0.5 text-[11px] text-primary-foreground">
                              {msg.imageName}
                            </div>
                          )}
                        </div>
                      )}
                      <p className="whitespace-pre-wrap break-words text-[13.5px] leading-relaxed">
                        {msg.content}
                      </p>
                    </div>
                  ) : msg.errorCode ? (
                    <Alert variant="warning" className="max-w-[96%]">
                      <AlertDescription className="space-y-2.5">
                        {msg.content && <RichText text={msg.content} />}
                        {msg.errorCode === "missing_api_key" && (
                          <>
                            <Separator />
                            <Button
                              size="sm"
                              onClick={() => void runComparePreset("wednesday-classic")}
                              disabled={isComparing}
                              className="gap-1.5"
                            >
                              <Play className="h-3.5 w-3.5" />
                              Simular escenario demo (sin API key)
                            </Button>
                          </>
                        )}
                      </AlertDescription>
                    </Alert>
                  ) : (
                    <Card className="w-full max-w-[96%]">
                      <CardContent className="px-3.5 py-2.5">
                        {msg.content ? (
                          <RichText text={msg.content} />
                        ) : msg.isStreaming ? (
                          <div className="flex items-center gap-2 text-xs text-muted-foreground">
                            <Spinner size="sm" variant="primary" />
                            <span>Elaborando respuesta...</span>
                          </div>
                        ) : null}
                      </CardContent>
                    </Card>
                  )}
                </article>
              );
            })
          )}

          {pendingDisambiguation.length > 0 && !isStreaming && (
            <Card variant="subtle">
              <CardHeader className="p-3 pb-2">
                <CardTitle className="text-xs font-semibold text-foreground">
                  Selecciona el lugar exacto al que te refieres
                </CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-1.5 p-3 pt-0">
                {pendingDisambiguation.map((opt) => (
                  <div
                    key={opt.id}
                    className="flex items-center justify-between gap-2 rounded-md border border-border bg-card p-1.5"
                  >
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => handleDisambiguationSelect(opt.id, opt.nombre)}
                      className="h-auto min-w-0 flex-1 flex-col items-start justify-start gap-0.5 px-2 py-1 text-left"
                    >
                      <span className="flex w-full items-center gap-1.5 text-xs font-medium text-foreground">
                        <MapPin className="h-3.5 w-3.5 shrink-0 text-primary" />
                        <span className="truncate">{opt.nombre}</span>
                      </span>
                      <span className="truncate pl-5 text-[11px] font-normal text-muted-foreground">
                        {opt.id} · {getPoiTypeLabel(opt.poi_type)}
                        {opt.similitud ? ` · afinidad ${opt.similitud.toFixed(2)}` : ""}
                      </span>
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => void openPoiDrawer(opt.id)}
                      className="h-7 shrink-0 px-2 text-[11.5px]"
                    >
                      Ficha
                    </Button>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          <div ref={bottomRef} />
        </div>
      </ScrollArea>

      <div className="shrink-0 border-t border-border bg-card p-3">
        {messages.length > 0 && (
          <div className="mb-2 flex gap-1.5 overflow-x-auto pb-1">
            {QUICK_PROMPT_CHIPS.slice(0, 5).map((chip) => (
              <Button
                key={chip.id}
                type="button"
                variant="secondary"
                size="sm"
                disabled={isStreaming}
                onClick={() => handleQuickChip(chip)}
                className="h-6 shrink-0 px-2 text-[11px]"
              >
                {chip.label}
              </Button>
            ))}
          </div>
        )}

        {previewUrl && attachedFile && (
          <Card variant="subtle" className="mb-2">
            <CardContent className="flex items-center gap-2.5 p-2">
              <img
                src={previewUrl}
                alt={attachedFile.name}
                className="h-12 w-12 rounded object-cover"
              />
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium text-foreground">{attachedFile.name}</p>
                <p className="tabular-nums text-[11px] text-muted-foreground">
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
            </CardContent>
          </Card>
        )}

        <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1.5">
          <div className="inline-flex items-center gap-2">
            <Switch
              id="switch-wheelchair"
              checked={wheelchairMode}
              onCheckedChange={(checked) => setWheelchairMode(checked)}
              aria-label="Activar modo silla de ruedas"
            />
            <Label
              htmlFor="switch-wheelchair"
              className="inline-flex cursor-pointer items-center gap-1 text-xs"
            >
              <Accessibility className="h-3.5 w-3.5 text-cobalt" />
              Silla de ruedas
            </Label>
          </div>

          <div className="inline-flex items-center gap-2">
            <Switch
              id="switch-rain"
              checked={rainMode}
              onCheckedChange={(checked) => setRainMode(checked)}
              aria-label="Activar modo lluvia"
            />
            <Label
              htmlFor="switch-rain"
              className="inline-flex cursor-pointer items-center gap-1 text-xs"
            >
              <CloudRain className="h-3.5 w-3.5 text-signal-teal" />
              Lluvia
            </Label>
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
