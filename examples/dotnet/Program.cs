using System.Net;
using System.Net.Http.Json;
using System.Net.Http.Headers;
using System.Text.Json;

// Standalone .NET example: no dependency on the Python application or its storage.
using var transport = new HttpClientHandler { AllowAutoRedirect = false };
using var client = new HttpClient(transport) {
    BaseAddress = new Uri(Environment.GetEnvironmentVariable("PUBLIC_RAG_URL")
        ?? throw new InvalidOperationException("Set PUBLIC_RAG_URL")),
    Timeout = TimeSpan.FromSeconds(30)
};
client.DefaultRequestHeaders.Add("X-API-Key", Environment.GetEnvironmentVariable("PUBLIC_RAG_API_KEY")
    ?? throw new InvalidOperationException("Set PUBLIC_RAG_API_KEY"));

async Task<JsonElement> Send(string path, object? payload, bool retrySafe = false, string? idempotencyKey = null) {
    for (var attempt = 0; ; attempt++) {
        using var request = new HttpRequestMessage(payload is null ? HttpMethod.Get : HttpMethod.Post, path);
        // Buffer explicitly: the API requires Content-Length and rejects chunked uploads.
        if (payload is not null) {
            request.Content = new ByteArrayContent(JsonSerializer.SerializeToUtf8Bytes(payload));
            request.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
        }
        if (idempotencyKey is not null) request.Headers.Add("Idempotency-Key", idempotencyKey);
        try {
            using var response = await client.SendAsync(request);
            if (retrySafe && attempt < 2 && (response.StatusCode == HttpStatusCode.TooManyRequests ||
                response.StatusCode == HttpStatusCode.ServiceUnavailable || response.StatusCode == HttpStatusCode.GatewayTimeout)) {
                await Task.Delay(TimeSpan.FromMilliseconds(250 * Math.Pow(2, attempt)));
                continue;
            }
            var result = await response.Content.ReadFromJsonAsync<JsonElement>();
            if (!response.IsSuccessStatusCode) {
                var requestId = response.Headers.TryGetValues("X-Request-ID", out var values) ? values.FirstOrDefault() : null;
                throw new InvalidOperationException($"RAG HTTP {(int)response.StatusCode}; request {requestId}");
            }
            return result;
        } catch (Exception error) when (retrySafe && attempt < 2 && (error is HttpRequestException || error is TaskCanceledException)) {
            await Task.Delay(TimeSpan.FromMilliseconds(250 * Math.Pow(2, attempt)));
        }
    }
}

try {
    var result = await Send("/api/v1/retrieve", new {
        question = "What supplier return and receiving policies apply to Acme temperature-sensitive products?",
        top_k = 5, mode = "hybrid"
    }, retrySafe: true);
    Console.WriteLine(result.GetRawText());
    // Grounded generation (may cost money; opt in explicitly, never retry automatically):
    if (args.Contains("--ask")) Console.WriteLine((await Send("/api/v1/ask", new {
        question = "Summarize the supplier receiving policy", top_k = 5, mode = "hybrid"
    })).GetRawText());
    // Upload only an explicitly selected file; retain the SAME key across retries/restarts.
    var ingestIndex = Array.IndexOf(args, "--ingest");
    if (ingestIndex >= 0) {
        var file = args[ingestIndex + 1];
        var key = Environment.GetEnvironmentVariable("PUBLIC_RAG_INGEST_KEY")
            ?? throw new InvalidOperationException("Set a persistent PUBLIC_RAG_INGEST_KEY for this document batch");
        Console.WriteLine((await Send("/api/v1/ingest", new { documents = new[] { new {
            filename = Path.GetFileName(file), content_base64 = Convert.ToBase64String(await File.ReadAllBytesAsync(file))
        }}}, retrySafe: true, idempotencyKey: key)).GetRawText());
    }
} catch (Exception error) when (error is HttpRequestException || error is TaskCanceledException || error is InvalidOperationException || error is JsonException) {
    Console.Error.WriteLine(error is InvalidOperationException ? error.Message : "RAG network failure or timeout");
    Environment.ExitCode = 1;
}
