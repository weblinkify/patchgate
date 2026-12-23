namespace DocumentVault.Documents;

/// <summary>Validation and version numbering. Pure functions, no I/O.</summary>
public static class DocumentRules
{
    public const int MaxTitleLength = 200;
    public const int MaxContentLength = 100_000;

    public static IReadOnlyList<string> ValidateTitle(string? title)
    {
        if (string.IsNullOrWhiteSpace(title))
        {
            return ["Title is required."];
        }

        return title.Length > MaxTitleLength
            ? [$"Title must be at most {MaxTitleLength} characters."]
            : [];
    }

    public static IReadOnlyList<string> ValidateContent(string? content)
    {
        if (content is null)
        {
            return ["Content is required."];
        }

        return content.Length > MaxContentLength
            ? [$"Content must be at most {MaxContentLength} characters."]
            : [];
    }

    /// <summary>The next version number: one more than the highest existing number, or 1.</summary>
    public static int NextVersionNumber(IEnumerable<DocumentVersion> existing)
    {
        ArgumentNullException.ThrowIfNull(existing);
        var highest = existing.Select(v => v.Number).DefaultIfEmpty(0).Max();
        return highest + 1;
    }
}
