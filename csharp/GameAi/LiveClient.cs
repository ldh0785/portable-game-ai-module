// Talk to a character over HTTP (game_ai.web with a model): thinking events, the checked line
// and warm-up. Events are collected on a worker thread and raised only inside Pump(), so
// call Pump() from the game's main thread (Unity: Update) and touch game objects in the handlers.
using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace GameAi
{
    public sealed class LiveClient : IDisposable
    {
        /// <summary>Play a thinking motion or show "...".</summary>
        public event Action OnThinkingStart;
        /// <summary>Stop it. Raised once for every OnThinkingStart, also after an error or Cancel.</summary>
        public event Action OnThinkingEnd;
        /// <summary>The line to show and the full event (status, action). The line may be null.</summary>
        public event Action<string, Dictionary<string, object>> OnDone;
        /// <summary>No line: a stable code such as unreachable, no_model or missing_field.</summary>
        public event Action<string> OnError;

        readonly HttpClient http;
        readonly ConcurrentQueue<(int turn, Dictionary<string, object> data)> queue =
            new ConcurrentQueue<(int, Dictionary<string, object>)>();
        CancellationTokenSource running;
        int turn;
        bool thinking;

        public LiveClient(string url = "http://127.0.0.1:8766", string token = null)
        {
            http = new HttpClient { BaseAddress = new Uri(url), Timeout = Timeout.InfiniteTimeSpan };
            if (token != null) http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
        }

        /// <summary>Send one player line: the JSON of a "begin" request. A turn still running is cancelled.</summary>
        public void Talk(string requestJson)
        {
            Cancel();
            running = new CancellationTokenSource();
            int id = turn;
            var stop = running.Token;
            Task.Run(() => Read(id, requestJson, stop));
        }

        /// <summary>Drop the current turn, for example when the player walks away.</summary>
        public void Cancel()
        {
            running?.Cancel();
            running = null;
            turn++;
            EndThinking();
        }

        /// <summary>Call when the player enters the character's trigger zone, and again a second later while
        /// the reply says "busy". Never throws; null when the server is unreachable.</summary>
        public Task<string> Warmup(string requestJson) => Post("/warmup", requestJson);

        /// <summary>What the character remembers about a player: the JSON of an "op" request (list, approve,
        /// reject, forget, reset). The done event's "memory" holds a new value and its token.</summary>
        public Task<string> Memory(string requestJson) => Post("/memory", requestJson);

        async Task<string> Post(string path, string requestJson)
        {
            try
            {
                using (var reply = await http.PostAsync(path, Body(requestJson)).ConfigureAwait(false))
                    return await reply.Content.ReadAsStringAsync().ConfigureAwait(false);
            }
            catch (Exception e) when (e is HttpRequestException || e is OperationCanceledException || e is IOException) { return null; }
        }

        /// <summary>Raise waiting events on the calling thread.</summary>
        public void Pump()
        {
            while (queue.TryDequeue(out var item))
            {
                if (item.turn != turn) continue;  // left over from a cancelled turn
                var e = item.data;
                switch (Json.Str(e, "event"))
                {
                    case "thinking_start": thinking = true; OnThinkingStart?.Invoke(); break;
                    case "thinking_end": EndThinking(); break;
                    case "done": EndThinking(); OnDone?.Invoke(Json.Str(e, "answer"), e); break;
                    case "cancelled": EndThinking(); break;
                    case "error": EndThinking(); OnError?.Invoke(Json.Str(e, "code")); break;
                }
            }
        }

        void EndThinking()
        {
            if (!thinking) return;
            thinking = false;
            OnThinkingEnd?.Invoke();
        }

        static StringContent Body(string json) => new StringContent(json, new UTF8Encoding(false), "application/json");

        void Fail(int id, string code) =>
            queue.Enqueue((id, new Dictionary<string, object> { ["event"] = "error", ["code"] = code }));

        async Task Read(int id, string json, CancellationToken stop)
        {
            try
            {
                using (var request = new HttpRequestMessage(HttpMethod.Post, "/talk") { Content = Body(json) })
                using (var reply = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, stop).ConfigureAwait(false))
                using (var stream = await reply.Content.ReadAsStreamAsync().ConfigureAwait(false))
                using (stop.Register(stream.Dispose))  // closing the connection cancels the turn on the server
                using (var reader = new StreamReader(stream, new UTF8Encoding(false)))
                {
                    if (reply.Content.Headers.ContentType?.MediaType != "text/event-stream")
                    {
                        var body = (Dictionary<string, object>)Json.Parse(await reader.ReadToEndAsync().ConfigureAwait(false));
                        Fail(id, Json.Str(body, "code") ?? "unexpected");
                        return;
                    }
                    bool ended = false;
                    string line;
                    while ((line = await reader.ReadLineAsync().ConfigureAwait(false)) != null)
                    {
                        if (!line.StartsWith("data: ", StringComparison.Ordinal)) continue;
                        var data = (Dictionary<string, object>)Json.Parse(line.Substring(6));
                        string name = Json.Str(data, "event");
                        ended |= name == "done" || name == "cancelled" || name == "error";
                        queue.Enqueue((id, data));
                    }
                    if (!ended) Fail(id, "disconnected");
                }
            }
            catch (Exception) { if (!stop.IsCancellationRequested) Fail(id, "unreachable"); }
        }

        public void Dispose()
        {
            Cancel();
            http.Dispose();
        }
    }
}
