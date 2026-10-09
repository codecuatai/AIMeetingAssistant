export type SseMessage = { event: string; data: string };

export function openNoteChatStream(url: string, onMessage: (message: SseMessage) => void): EventSource {
  const source = new EventSource(url);
  for (const eventName of ["message.start", "message.delta", "citation", "message.done"]) {
    source.addEventListener(eventName, (event) => {
      const message = event as MessageEvent<string>;
      onMessage({ event: eventName, data: message.data });
    });
  }
  return source;
}
