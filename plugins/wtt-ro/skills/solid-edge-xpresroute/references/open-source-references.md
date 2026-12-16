# Open-source reference starting points

Reviewed 2026-11-06. These are reference candidates, not bundled or tested dependencies. No third-party source has been copied into this skill.

| Source | Observed license/status | Intended use |
|---|---|---|
| https://github.com/SolidEdgeCommunity/Samples | MIT; archived May 19, 2020 | Inspect general and assembly automation samples for reusable patterns. Do not assume a complete three-stage XpresRoute example exists. |
| https://github.com/SolidEdgeCommunity/SDK | MIT; archived September 26, 2022 | Inspect .NET COM/helper patterns; the repository identifies SolidEdgeSDK.cs as its primary include. |

Before incorporating source, retrieve the actual files and full license, record the exact revision and file paths, preserve required notices, inspect dependencies, and compile/test against the user's 2026 installation. Do not treat publicly downloadable vendor models as open source without their reuse terms. Do not conflate Solid Edge Community Edition licensing with the licenses of these independent code repositories.

Use the installed Siemens SDK for authoritative signatures. Historical Siemens relationships API reference:
https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgeAssembly~Relations3d_members.html

That page lists AddAxial, AddPlanar and AddAngular as relationship methods. Treat them as discovery anchors and verify signatures, occurrence references, normals and solver behavior for 2026 before implementation. It does not establish availability of a complete routing automation API.

For a demonstration without a supplied model, build a clearly labeled synthetic assembly using original simple pipe/fitting geometry and stated sample dimensions after CAD access is available. Never describe it as WTT's approved skid or a manufacturer-certified fitting. Keep this demonstration separate from production assemblies.
