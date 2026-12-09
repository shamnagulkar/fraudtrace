package edu.vpkbiet.fraudtrace.message;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.List;
import edu.vpkbiet.fraudtrace.auth.CurrentUser;
import edu.vpkbiet.fraudtrace.casefile.CaseDtos.MessageDto;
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

/**
 * Optional O1. A human attaches a victim-supplied message to a case. The request has only the text:
 * there is no transaction field, and an unknown field such as "txId" is rejected (400), so no API
 * links a message to a transaction (TC15). Append-only: no PUT, PATCH or DELETE.
 */
@RestController
@RequestMapping("/api/cases/{id}/messages")
public class MessageController {

    public record MessageRequest(@NotBlank @Size(max = 2000) String text) { }

    private final MessageService messages;
    private final CaseService cases;
    private final UserDirectory directory;

    public MessageController(MessageService messages, CaseService cases, UserDirectory directory) {
        this.messages = messages;
        this.cases = cases;
        this.directory = directory;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public MessageDto add(@PathVariable long id, @Valid @RequestBody MessageRequest body, @AuthenticationPrincipal CurrentUser me) {
        cases.require(id);
        return messages.add(id, body.text(), me);
    }

    @GetMapping
    @Transactional(readOnly = true)
    public List<MessageDto> list(@PathVariable long id) {
        cases.require(id);
        return messages.list(id, directory.usernames());
    }
}
