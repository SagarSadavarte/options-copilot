---
status: Draft
module: ui-shell
owner: Frontend Architect
version: 1.0
---
# Shell Spec — {{project_name}}

Status: Draft   <!-- only a human may set Approved -->
Execution mode: {{mvp | production}}

## Brand
- Short badge: {{e.g. AK}}   Title: {{app title}}   Theme accent: {{#hex}}

## Tenancy & roles
- Multi-tenant: {{yes/no}}   Tenant header: {{X-Tenant-Id}}
- Roles: {{list}}   Admin bypass roles: {{list}}

## Auth endpoints
- Login: {{url}}   Admin login: {{url or n/a}}   Profile: {{url}}   Entitlements: {{url}}
- Reset-safe routes: {{/reset-password, /profile}}

## Menu (source of truth for MenuItem[])
| id | label | icon | route | requiredFeature | requiredRoles | group | children |
|----|-------|------|-------|-----------------|---------------|-------|----------|

## Header
- Search: {{on/off}}  Tenant switcher: {{on/off}}  Notifications: {{local | remote:<key> | off}}

## Landing
- Role homes: {{ROLE -> route}}   Default home: {{route}}

## Remotes (if module federation)
| key | route | feature | dev URL |
|-----|-------|---------|---------|

## Out of scope for this iteration
- {{...}}
