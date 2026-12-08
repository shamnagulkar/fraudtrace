package edu.vpkbiet.fraudtrace.note;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.Map;
import edu.vpkbiet.fraudtrace.audit.AuditAction;
import edu.vpkbiet.fraudtrace.audit.AuditService;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.NoteDto;
import edu.vpkbiet.fraudtrace.casefile.CaseService;
import edu.vpkbiet.fraudtrace.user.UserDirectory;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** Notes are append-only: there is a POST and a GET, and deliberately no PUT, PATCH or DELETE. */
@RestController
@RequestMapping("/api/cases/{id}/notes")
public class NoteController {

    public record NoteRequest(@NotBlank @Size(max = 5000) String body) { }

    private final NoteRepository notes;
    private final CaseService cases;
    private final UserDirectory directory;
    private final AuditService audit;

    public NoteController(NoteRepository notes, CaseService cases, UserDirectory directory, AuditService audit) {
        this.notes = notes;
        this.cases = cases;
        this.directory = directory;
        this.audit = audit;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @Transactional
    public NoteDto add(@PathVariable long id, @Valid @RequestBody NoteRequest body, @AuthenticationPrincipal CurrentUser me) {
        cases.require(id);
        Note note = notes.save(new Note(id, me.id(), body.body()));
        audit.record(me, AuditAction.NOTE_ADD, "NOTE", note.getId(), Map.of("caseId", id), true);
        return new NoteDto(note.getId(), me.username(), note.getBody(), note.getCreatedAt());
    }

    @GetMapping
    @Transactional(readOnly = true)
    public List<NoteDto> list(@PathVariable long id) {
        cases.require(id);
        Map<Long, String> names = directory.usernames();
        return notes.findByCaseIdOrderByIdAsc(id).stream()
                .map(n -> new NoteDto(n.getId(), names.get(n.getAuthorId()), n.getBody(), n.getCreatedAt())).toList();
    }
}
