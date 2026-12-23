using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace DocumentVault.IntegrationTests;

/// <summary>A clock the test can move forward.</summary>
internal sealed class ManualClock(DateTimeOffset start) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = start;

    public override DateTimeOffset GetUtcNow() => Now;
}

public sealed class GrantExpiryApiTests : IAsyncLifetime
{
    private readonly string _databasePath = Path.Combine(Path.GetTempPath(), $"vault-{Guid.NewGuid():N}.db");
    private readonly ManualClock _clock = new(new DateTimeOffset(2026, 3, 1, 12, 0, 0, TimeSpan.Zero));
    private WebApplicationFactory<Program> _factory = null!;

    public Task InitializeAsync()
    {
        _factory = new WebApplicationFactory<Program>().WithWebHostBuilder(builder =>
        {
            builder.UseSetting("ConnectionStrings:Vault", $"Data Source={_databasePath};Pooling=False");
            builder.ConfigureServices(services => services.AddSingleton<TimeProvider>(_clock));
        });
        return Task.CompletedTask;
    }

    public async Task DisposeAsync()
    {
        await _factory.DisposeAsync();
        File.Delete(_databasePath);
    }

    private HttpClient As(string user)
    {
        var client = _factory.CreateClient();
        client.DefaultRequestHeaders.Add("X-User-Id", user);
        return client;
    }

    private async Task<Guid> CreateDocumentAsync()
    {
        var response = await As("alice").PostAsJsonAsync("/documents", new { title = "Contract", content = "v1" });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        return (await response.Content.ReadFromJsonAsync<DocumentResponse>(VaultFactory.Json))!.Id;
    }

    private Task<HttpResponseMessage> GrantAsync(Guid id, object body) =>
        As("alice").PutAsJsonAsync($"/documents/{id}/grants/bob", body);

    [Fact]
    [Trait("AC", "AC-001")]
    public async Task Grantee_gets_404_after_expiry()
    {
        var id = await CreateDocumentAsync();
        var grant = await GrantAsync(id, new { level = "Read", expiresAt = _clock.Now.AddHours(1) });
        Assert.Equal(HttpStatusCode.OK, grant.StatusCode);

        _clock.Now = _clock.Now.AddHours(2);

        Assert.Equal(HttpStatusCode.NotFound, (await As("bob").GetAsync($"/documents/{id}")).StatusCode);
        var list = await (await As("bob").GetAsync("/documents")).Content.ReadFromJsonAsync<List<DocumentSummary>>(VaultFactory.Json);
        Assert.Empty(list!);
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Grantee_can_read_before_expiry()
    {
        var id = await CreateDocumentAsync();
        await GrantAsync(id, new { level = "Read", expiresAt = _clock.Now.AddHours(1) });

        _clock.Now = _clock.Now.AddMinutes(59);

        Assert.Equal(HttpStatusCode.OK, (await As("bob").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Theory]
    [Trait("AC", "AC-003")]
    [InlineData(0)]
    [InlineData(-60)]
    public async Task Expiry_not_in_the_future_is_rejected(int minutesFromNow)
    {
        var id = await CreateDocumentAsync();
        var grant = await GrantAsync(id, new { level = "Read", expiresAt = _clock.Now.AddMinutes(minutesFromNow) });
        Assert.Equal(HttpStatusCode.BadRequest, grant.StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-004")]
    public async Task Grant_without_expiry_still_works_much_later()
    {
        var id = await CreateDocumentAsync();
        await GrantAsync(id, new { level = "Read" });

        _clock.Now = _clock.Now.AddYears(5);

        Assert.Equal(HttpStatusCode.OK, (await As("bob").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    [Trait("AC", "AC-002")]
    public async Task Grant_response_includes_the_expiry()
    {
        var id = await CreateDocumentAsync();
        var expires = _clock.Now.AddDays(3);
        var response = await GrantAsync(id, new { level = "Write", expiresAt = expires });
        var body = await response.Content.ReadFromJsonAsync<GrantResponse>(VaultFactory.Json);
        Assert.Equal(expires, body!.ExpiresAt);
    }
}
