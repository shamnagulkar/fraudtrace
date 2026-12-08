package edu.vpkbiet.fraudtrace.audit;

/** Every audited action (02 §3). Each user action writes exactly one audit row (TC17). */
public enum AuditAction {
    LOGIN_SUCCESS, LOGIN_FAILURE, ACCESS_DENIED,
    CASE_CREATE, CASE_VIEW, CASE_UPDATE,
    TRACE_RUN, TRACE_SENSITIVITY,
    NOTE_ADD, MESSAGE_ADD, DECISION_SET, REPORT_GENERATE,
    USER_CREATE, USER_UPDATE, USER_DISABLE, USER_ENABLE
}
