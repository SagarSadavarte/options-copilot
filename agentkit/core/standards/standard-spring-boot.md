---
id: standard-spring-boot
version: 1.0.0
applies_to: ["**/src/main/java/**", "**/application*.yml", "**/pom.xml", "**/build.gradle*"]
---
# Spring Boot Standard (3.x)

## Rules
### Layering
1. MUST follow the layers domain → application → infrastructure → api (see `standard-java.md`). Controllers call application services only, never repositories.
2. MUST keep `domain` free of Spring and JPA annotations where feasible. If you use JPA entities, map them in `infrastructure`.
3. MUST use constructor injection with `final` fields. MUST NOT use field `@Autowired`.

### Configuration
4. MUST bind config with `@ConfigurationProperties` records annotated `@Validated`. SHOULD NOT scatter `@Value`.
5. MUST externalize secrets through env vars or a secret manager. MUST NOT commit secrets in `application*.yml`.
6. MUST use profiles `local`, `test`, `dev`, `staging`, `prod`. `prod` MUST be the safe default: no H2, no debug endpoints.

### Transactions
7. MUST put `@Transactional` on application-layer public methods only. Never on controllers or repositories' callers in `api`.
8. MUST use `@Transactional(readOnly = true)` for queries.
9. MUST NOT make remote calls (HTTP, Kafka send without outbox) inside a DB transaction. Use the transactional outbox.
10. MUST NOT rely on self-invocation of `@Transactional` methods, because proxies bypass the annotation.

### Validation & Errors
11. MUST validate request DTOs with Jakarta Bean Validation (`@Valid`). Enforce domain invariants in domain code.
12. MUST return errors as `ProblemDetail` (RFC 9457) through a single `@RestControllerAdvice`. Enable `spring.mvc.problemdetails.enabled=true`.
13. MUST NOT leak stack traces or internal messages to clients.

### Operations
14. MUST expose Actuator `health` (liveness/readiness), `info`, `prometheus`. Other endpoints MUST be disabled or secured.
15. MUST enable graceful shutdown and set explicit timeouts on all outbound clients.

### Testing
16. MUST use slices: `@WebMvcTest` (api), `@DataJpaTest` (persistence), `@JsonTest`. Use `@SpringBootTest` only for integration tests.
17. MUST use Testcontainers (PostgreSQL, Kafka) for integration tests, with `@ServiceConnection`. MUST NOT use H2 as a stand-in for Postgres.

## Examples
```java
// GOOD
@Service
@RequiredArgsConstructor
class ApproveInvoice {
  private final InvoiceRepository invoices;
  private final Outbox outbox;
  @Transactional
  public void handle(ApproveInvoiceCommand cmd) {
    var inv = invoices.get(cmd.tenantId(), cmd.invoiceId());
    inv.approve();
    outbox.add(InvoiceApproved.from(inv));
  }
}

@RestControllerAdvice
class ApiErrors {
  @ExceptionHandler(NotFoundException.class)
  ProblemDetail notFound(NotFoundException e) {
    var pd = ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, e.getMessage());
    pd.setType(URI.create("https://errors.example.com/not-found"));
    return pd;
  }
}

// BAD
@RestController class C { @Autowired InvoiceRepo repo; }       // field injection, skips app layer
@Transactional void approve() { restClient.post(...); }      // remote call in transaction
```

## Tooling
- ArchUnit (layering, no field injection), Spring Boot Actuator, Testcontainers.
- `spring-boot-configuration-processor` for typed config metadata.
