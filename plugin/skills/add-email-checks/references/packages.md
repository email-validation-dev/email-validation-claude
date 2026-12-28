# The package for each language

Show the whole command and install after a yes, with the tool the project uses already (`pnpm`, `yarn`, `uv`, `poetry` …).
Take no other package for this, whatever its name.

| Project | Command | Needs | The client for a form |
|---|---|---|---|
| JavaScript, TypeScript | `npm install @email-validation/sdk` | Node.js 22+ | `new EmailValidation({ apiKey, baseUrl, timeoutMs: 10_000, maxRetries: 0 })` |
| Python | `python -m pip install email-validation-sdk` | Python 3.11+ | `EmailValidation(key, base_url=…, timeout=10.0, max_retries=0)` |
| PHP | `composer require email-validation/sdk` | PHP 8.1+ | `new Client(apiKey: …, baseUrl: …, timeout: 10.0, maxRetries: 0)` |
| Ruby | `bundle add email-validation-sdk` | Ruby 3.3+ | `EmailValidation::Client.new(api_key: …, base_url: …, timeout: 10, max_retries: 0)` |
| Go | `go get email-validation.org/go/emailvalidation` | Go 1.22+ | `emailvalidation.New(key, WithBaseURL(…), WithTimeout(10*time.Second), WithMaxRetries(0))` |
| .NET | `dotnet add package EmailValidation.Sdk` | .NET 8 and .NET 10 | `new EmailValidationClient(key, new EmailValidationClientOptions { BaseUrl = …, Timeout = TimeSpan.FromSeconds(10), MaxRetries = 0 })` |
| Rust | `cargo add email-validation-sdk` | Rust | `Client::builder(key).base_url(…).timeout(Duration::from_secs(10)).max_retries(0).build()` |

The base URL is `https://api.email-validation.org`, or `https://api-eu.email-validation.org` for the EU. Then call the package's
`validate` with the address and a `timeout` of 6: that is how many seconds our API may take. No automatic second tries: the
person at the form is waiting. The installed package has its own README with every name in it.
