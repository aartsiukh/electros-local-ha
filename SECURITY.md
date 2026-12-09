# Security and privacy

This integration talks to the station's local HTTP/WebSocket interface. The observed firmware does not require authentication or encrypt the local connection. Do not expose that interface to the Internet.

Raw station frames may include Wi-Fi and device credentials. Do not attach them to public issues. This integration parses selected numeric fields and status; it never logs complete station frames.

Use a redacted bug report containing software versions and numeric readings only. For a security problem, contact the repository owner privately before publishing exploitable details. GitHub private vulnerability reporting, if enabled for this repository, is preferable to a public issue.

Experimental control is disabled by default. Enabling it permits real charging start/stop commands and current changes within the user-configured limit. The firmware's supported range is not proof of the electrical rating of a particular installation.
