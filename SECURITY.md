# Security policy

## Supported versions

Maintenance expectations follow the default branch of [anthonyjohn17/vibeDoc-PM-agent-2.0](https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0). There is **no formal LTS matrix** yet; security-relevant fixes land on `main`.

## Reporting a vulnerability

**Please do not** file a public issue for undisclosed vulnerabilities.

### Preferred channel

Use **[GitHub private vulnerability reporting](https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0/security/advisories/new)** for this repository if it is enabled on the fork/host you use.

Include:

- Description and impact  
- Steps to reproduce  
- Affected version / commit  
- Suggested mitigation (optional)

### Response

I aim to acknowledge within **a few days** for valid reports; timeline for fixes depends on severity and capacity.

## Product security notes

- **API keys** belong in environment variables or your host’s secret store — never in git.  
- The app calls **external APIs** (SiliconFlow; optional MCP endpoints). Review data you send.  
- **Temporary files** may be created for downloads; treat the runtime directory as non-persistent.  
- **Dependencies** should be updated deliberately; run your own `pip audit` / scanner in CI if you deploy widely.

## Safe development

```bash
# Good: env-based config
export SILICONFLOW_API_KEY=...

# Bad: committing secrets
# SILICONFLOW_API_KEY=sk-...   # never commit this
```

## Contact

- **GitHub:** [anthonyjohn17](https://github.com/anthonyjohn17)  
- **Non-security bugs:** use [Issues](https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0/issues)

Thank you for disclosing issues responsibly.
