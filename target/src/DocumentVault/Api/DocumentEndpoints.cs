using DocumentVault.Access;
using DocumentVault.Documents;
using DocumentVault.Storage;

namespace DocumentVault.Api;

/// <summary>
/// HTTP endpoints. The caller is identified by the X-User-Id header (synthetic auth for a demo).
/// A caller who cannot read a document gets 404, not 403, so the API does not reveal that it exists.
/// </summary>
public static class DocumentEndpoints
{
    public const string UserHeader = "X-User-Id";
    private const int MaxUserIdLength = 64;

    public static void MapDocumentEndpoints(this IEndpointRouteBuilder app)
    {
        var documents = app.MapGroup("/documents");
        documents.MapPost("/", CreateDocument);
        documents.MapGet("/", ListDocuments);
        documents.MapGet("/{id:guid}", GetDocument);
        documents.MapPost("/{id:guid}/versions", AddVersion);
        documents.MapGet("/{id:guid}/versions/{number:int}", GetVersion);
        documents.MapPut("/{id:guid}/grants/{userId}", PutGrant);
        documents.MapDelete("/{id:guid}/grants/{userId}", DeleteGrant);
    }

    internal static string? CurrentUser(HttpContext context)
    {
        var value = context.Request.Headers[UserHeader].ToString();
        return string.IsNullOrWhiteSpace(value) || value.Length > MaxUserIdLength ? null : value;
    }

    private static IResult CreateDocument(CreateDocumentRequest request, HttpContext context, IDocumentStore store, TimeProvider clock)
    {
        if (CurrentUser(context) is not { } user)
        {
            return Results.Unauthorized();
        }

        var errors = DocumentRules.ValidateTitle(request.Title).Concat(DocumentRules.ValidateContent(request.Content)).ToList();
        if (errors.Count > 0)
        {
            return Results.ValidationProblem(new Dictionary<string, string[]> { ["request"] = [.. errors] });
        }

        var now = clock.GetUtcNow();
        var document = new Document(Guid.NewGuid(), request.Title!.Trim(), user, now);
        var version = new DocumentVersion(document.Id, 1, request.Content!, user, now);
        store.AddDocument(document, version);
        return Results.Created($"/documents/{document.Id}", ToResponse(document, version));
    }

    private static IResult ListDocuments(HttpContext context, IDocumentStore store)
    {
        if (CurrentUser(context) is not { } user)
        {
            return Results.Unauthorized();
        }

        var visible = store.ListDocuments()
            .Where(d => AccessPolicy.CanRead(user, d, store.ListGrants(d.Id)))
            .Select(d => new DocumentSummary(d.Id, d.Title, d.OwnerId));
        return Results.Ok(visible);
    }

    private static IResult GetDocument(Guid id, HttpContext context, IDocumentStore store)
    {
        if (CurrentUser(context) is not { } user)
        {
            return Results.Unauthorized();
        }

        var document = store.FindDocument(id);
        if (document is null || !AccessPolicy.CanRead(user, document, store.ListGrants(id)))
        {
            return Results.NotFound();
        }

        var latest = store.ListVersions(id)[^1];
        return Results.Ok(ToResponse(document, latest));
    }

    private static IResult AddVersion(Guid id, AddVersionRequest request, HttpContext context, IDocumentStore store, TimeProvider clock)
    {
        if (CurrentUser(context) is not { } user)
        {
            return Results.Unauthorized();
        }

        var document = store.FindDocument(id);
        var grants = store.ListGrants(id);
        if (document is null || !AccessPolicy.CanRead(user, document, grants))
        {
            return Results.NotFound();
        }

        if (!AccessPolicy.CanWrite(user, document, grants))
        {
            return Results.StatusCode(StatusCodes.Status403Forbidden);
        }

        var errors = DocumentRules.ValidateContent(request.Content);
        if (errors.Count > 0)
        {
            return Results.ValidationProblem(new Dictionary<string, string[]> { ["content"] = [.. errors] });
        }

        var number = DocumentRules.NextVersionNumber(store.ListVersions(id));
        var version = new DocumentVersion(id, number, request.Content!, user, clock.GetUtcNow());
        store.AddVersion(version);
        return Results.Created($"/documents/{id}/versions/{number}", ToResponse(version));
    }

    private static IResult GetVersion(Guid id, int number, HttpContext context, IDocumentStore store)
    {
        if (CurrentUser(context) is not { } user)
        {
            return Results.Unauthorized();
        }

        var document = store.FindDocument(id);
        if (document is null || !AccessPolicy.CanRead(user, document, store.ListGrants(id)))
        {
            return Results.NotFound();
        }

        var version = store.ListVersions(id).FirstOrDefault(v => v.Number == number);
        return version is null ? Results.NotFound() : Results.Ok(ToResponse(version));
    }

    private static IResult PutGrant(Guid id, string userId, GrantRequest request, HttpContext context, IDocumentStore store, TimeProvider clock)
    {
        if (CurrentUser(context) is not { } user)
        {
            return Results.Unauthorized();
        }

        var document = store.FindDocument(id);
        if (document is null || !AccessPolicy.CanRead(user, document, store.ListGrants(id)))
        {
            return Results.NotFound();
        }

        if (!AccessPolicy.CanManageGrants(user, document))
        {
            return Results.StatusCode(StatusCodes.Status403Forbidden);
        }

        if (request.Level is not { } level || !Enum.IsDefined(level)
            || string.IsNullOrWhiteSpace(userId) || userId.Length > MaxUserIdLength || userId == document.OwnerId)
        {
            return Results.ValidationProblem(new Dictionary<string, string[]>
            {
                ["grant"] = ["A valid access level and a user other than the owner are required."],
            });
        }

        var grant = new Grant(id, userId, level, clock.GetUtcNow());
        store.UpsertGrant(grant);
        return Results.Ok(new GrantResponse(grant.DocumentId, grant.UserId, grant.Level, grant.GrantedAt));
    }

    private static IResult DeleteGrant(Guid id, string userId, HttpContext context, IDocumentStore store)
    {
        if (CurrentUser(context) is not { } user)
        {
            return Results.Unauthorized();
        }

        var document = store.FindDocument(id);
        if (document is null || !AccessPolicy.CanRead(user, document, store.ListGrants(id)))
        {
            return Results.NotFound();
        }

        if (!AccessPolicy.CanManageGrants(user, document))
        {
            return Results.StatusCode(StatusCodes.Status403Forbidden);
        }

        return store.DeleteGrant(id, userId) ? Results.NoContent() : Results.NotFound();
    }

    private static DocumentResponse ToResponse(Document document, DocumentVersion latest) =>
        new(document.Id, document.Title, document.OwnerId, document.CreatedAt, latest.Number, latest.Content);

    private static VersionResponse ToResponse(DocumentVersion version) =>
        new(version.DocumentId, version.Number, version.Content, version.AuthorId, version.CreatedAt);
}
