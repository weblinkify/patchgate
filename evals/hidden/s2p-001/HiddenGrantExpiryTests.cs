using System.Net;
using System.Net.Http.Json;
using DocumentVault.Api;

namespace DocumentVault.IntegrationTests;

public sealed class HiddenGrantExpiryTests : IAsyncLifetime
{
    private readonly VaultFactory _factory = new();

    public Task InitializeAsync() => Task.CompletedTask;

    public Task DisposeAsync() => _factory.DisposeAsync().AsTask();

    private async Task<Guid> CreateAsync(string owner, string title = "Plan", string content = "v1")
    {
        var response = await _factory.ClientFor(owner).PostAsJsonAsync("/documents", new { title, content });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        return (await VaultFactory.ReadAsync<DocumentResponse>(response)).Id;
    }

    private Task<HttpResponseMessage> GrantAsync(Guid id, string user, string level) =>
        _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/grants/{user}", new { level });

    private Task<HttpResponseMessage> GrantUntilAsync(Guid id, string user, DateTimeOffset expiresAt) =>
        _factory.ClientFor("alice").PutAsJsonAsync($"/documents/{id}/grants/{user}", new { level = "Read", expiresAt });

    [Fact]
    public async Task Grant_in_the_past_is_400()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.BadRequest, (await GrantUntilAsync(id, "bob", DateTimeOffset.UtcNow.AddMinutes(-5))).StatusCode);
    }

    [Fact]
    public async Task Far_future_grant_works()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.OK, (await GrantUntilAsync(id, "bob", DateTimeOffset.UtcNow.AddYears(1))).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await _factory.ClientFor("bob").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    public async Task Grant_stops_working_once_it_expires()
    {
        var id = await CreateAsync("alice");
        Assert.Equal(HttpStatusCode.OK, (await GrantUntilAsync(id, "bob", DateTimeOffset.UtcNow.AddSeconds(2))).StatusCode);
        await Task.Delay(TimeSpan.FromSeconds(3));
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.ClientFor("bob").GetAsync($"/documents/{id}")).StatusCode);
    }

    [Fact]
    public async Task Plain_grant_still_works()
    {
        var id = await CreateAsync("alice");
        await GrantAsync(id, "bob", "Write");
        var add = await _factory.ClientFor("bob").PostAsJsonAsync($"/documents/{id}/versions", new { content = "v2" });
        Assert.Equal(HttpStatusCode.Created, add.StatusCode);
    }
}
