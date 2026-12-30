package TaskApp {
    // 1. Imports
    private import ScalarValues::*;

    // 2. Payloads & Signals
    item def TaskPayload;
    item def StoreQuery;
    item def ReminderEvent;
    item def PublishTask;
    item def StartTask;
    item def CompleteTask;
    item def ReopenTask;
    item def ArchiveTask;

    // 3. Ports
    port def ApiPort {
        in item req : TaskPayload;
        out item res : TaskPayload;
    }

    port def StorePort {
        in item query : StoreQuery;
        out item result : TaskPayload;
    }

    port def NotifyPort {
        in item reminder : ReminderEvent;
    }

    // 4. Behaviors (State Machine + Activity Flows)
    state def TaskLifecycle {
        entry; then draft;
        state draft;
        state open;
        state in_progress;
        state completed;
        state archived;

        transition draft_to_open
            first draft
            accept PublishTask
            then open;
        transition open_to_in_progress
            first open
            accept StartTask
            then in_progress;
        transition in_progress_to_completed
            first in_progress
            accept CompleteTask
            then completed;
        transition completed_to_open
            first completed
            accept ReopenTask
            then open;
        transition completed_to_archived
            first completed
            accept ArchiveTask
            then archived;
    }

    action def CreateAndNotifyTaskFlow {
        doc /* End-to-end flow for creating a task, validating optional due dates, persisting records, and dispatching reminders. */
        in attribute hasDueDate : Boolean;

        first start then taskApp.webClient.renderTaskBoard;
        first taskApp.webClient.renderTaskBoard then taskApp.taskApi.handleTaskCrud;
        first taskApp.taskApi.handleTaskCrud then checkDueDate;

        decide checkDueDate;
            if hasDueDate then taskApp.taskApi.validateDueDate;
            else readyToPersist;

        merge readyToPersist;
        first taskApp.taskApi.validateDueDate then readyToPersist;
        first readyToPersist then parallelPersistAndNotify;

        fork parallelPersistAndNotify;
            then taskApp.taskStore.persistTasks;
            then taskApp.taskApi.dispatchDueReminder;

        first taskApp.taskApi.dispatchDueReminder then taskApp.notifier.sendDueDateAlert;
        first taskApp.notifier.sendDueDateAlert then taskApp.webClient.renderReminderBanner;

        join persistAndNotifyJoined;
        first taskApp.taskStore.persistTasks then persistAndNotifyJoined;
        first taskApp.webClient.renderReminderBanner then persistAndNotifyJoined;
        first persistAndNotifyJoined then done;

        flow of TaskPayload from taskApp.taskApi.handleTaskCrud to taskApp.taskStore.persistTasks;
        flow of ReminderEvent from taskApp.taskApi.dispatchDueReminder to taskApp.notifier.sendDueDateAlert;
    }

    action def CompleteAndArchiveTaskFlow {
        doc /* [INFERRED: src/task_store.py] Workflow for filtering due tasks, updating completion state, and archiving closed records. */

        first start then taskApp.webClient.filterByDueDate;
        first taskApp.webClient.filterByDueDate then taskApp.taskApi.handleTaskCrud;
        first taskApp.taskApi.handleTaskCrud then taskApp.taskStore.archiveCompletedTasks;
        first taskApp.taskStore.archiveCompletedTasks then done;

        flow of StoreQuery from taskApp.taskApi.handleTaskCrud to taskApp.taskStore.archiveCompletedTasks;
    }

    // 5. Actors & Component Definitions
    part def TeamMember {
        doc /* Team member organizing tasks, deadlines, and board views. */
    }
    part def ReminderScheduler {
        doc /* Automated background scheduler triggering due-date reminder alerts. */
    }

    part def WebClientDef {
        doc /* TypeScript React UI for browsing the task board, filtering due dates, and displaying reminder banners. */
        port apiOut : ~ApiPort;

        perform action <'FUNC-UI-0001'> renderTaskBoard {
            doc /* Render the task board columns, status badges, and creation controls. */
        }
        perform action <'FUNC-UI-0002'> filterByDueDate {
            doc /* Filter visible tasks by due date criteria. */
        }
        perform action <'FUNC-UI-0003'> renderReminderBanner {
            doc /* [INFERRED: src/web_client.tsx] Display reminder delivery status banners in the task board header. */
        }
    }

    part def TaskApiDef {
        doc /* Python API layer handling task CRUD, due-date validation, and asynchronous reminder dispatch. */
        attribute maxTitleLength : Integer = 100;
        port apiIn : ApiPort;
        port storeOut : ~StorePort;
        port notifyOut : ~NotifyPort;

        exhibit state lifecycle : TaskLifecycle;

        perform action <'FUNC-API-0001'> handleTaskCrud {
            doc /* Handle task creation, retrieval, status updates, and deletion requests. */
        }
        perform action <'FUNC-API-0002'> validateDueDate {
            doc /* Parse and validate ISO 8601 task due dates and scheduling bounds. */
        }
        perform action <'FUNC-API-0003'> dispatchDueReminder {
            doc /* Enqueue reminder events for tasks approaching their due date. */
        }
    }

    part def TaskStoreDef {
        doc /* Python storage layer persisting active tasks and archiving completed records. */
        port storeIn : StorePort;

        perform action <'FUNC-STR-0001'> persistTasks {
            doc /* Save and load active task records reliably across requests. */
        }
        perform action <'FUNC-STR-0002'> archiveCompletedTasks {
            doc /* Move completed tasks into archive storage for auditability. */
        }
    }

    part def NotifierDef {
        doc /* Python notification worker delivering due-date alerts asynchronously. */
        port notifyIn : NotifyPort;

        perform action <'FUNC-NTF-0001'> sendDueDateAlert {
            doc /* Format and deliver due-date reminder alerts without blocking API writes. */
        }
    }

    // 6. System Assembly
    part def TaskSystemDef {
        doc /* Root system architecture connecting WebClient, TaskApi, TaskStore, and Notifier. */
        part webClient : WebClientDef;
        part taskApi : TaskApiDef;
        part taskStore : TaskStoreDef;
        part notifier : NotifierDef;

        connect webClient.apiOut to taskApi.apiIn;
        connect taskApi.storeOut to taskStore.storeIn;
        connect taskApi.notifyOut to notifier.notifyIn;
    }

    part <'FUNC-SYS-0001'> taskApp : TaskSystemDef {
        doc /* Root task management showcase application instance. */
    }

    // 6b. Use Cases (Black-box User Goals)
    use case <'UC-TSK-0001'> manageTasksAndDueDates {
        doc /* Browse the task board, create/update tasks, validate due dates, and archive completed items. */
        subject sys = taskApp;
        actor member : TeamMember;
        objective {
            doc /* Track team work items cleanly from draft through archival. */
        }
        perform action createFlow : CreateAndNotifyTaskFlow;
        perform action archiveFlow : CompleteAndArchiveTaskFlow;
    }

    use case <'UC-TSK-0002'> notifyUpcomingDeadlines {
        doc /* Schedule and display asynchronous reminder alerts for tasks approaching their due dates. */
        subject sys = taskApp;
        actor member : TeamMember;
        actor scheduler : ReminderScheduler;
        objective {
            doc /* Keep team members informed of approaching deadlines without blocking API writes. */
        }
        perform action alertFlow : CreateAndNotifyTaskFlow;
    }

    // 7. Requirements (Functional + Quality/Constraint)
    requirement def MaxTitleLengthReq {
        subject api : TaskApiDef;
        require constraint { api.maxTitleLength <= 120 }
    }

    requirement <'REQ-SYS-0001'> taskAppReqs {
        doc /* Top-level requirements for the TaskApp showcase workspace. */

        requirement <'REQ-SYS-0002'> functionalReqs {
            doc /* Core functional requirements across UI, API, storage, and notifications. */

            requirement <'REQ-UI-0001'> taskBoardUi {
                doc /* Users can browse tasks across lifecycle columns with status badges.
                @attach REQ-UI-0001/board-wireframe.png Task Board Wireframe
                */
            }

            requirement <'REQ-UI-0002'> dueDateFilterUi {
                doc /* Users can filter tasks by their due date in the board view. */
            }

            requirement <'REQ-UI-0003'> reminderBannerUi {
                doc /* [INFERRED: src/web_client.tsx] Users see delivery status banners when due-date reminders are scheduled.
                @attach shared/reminder-policy.md Shared Reminder Delivery Policy
                */
            }

            requirement <'REQ-API-0001'> taskCrudApi {
                doc /* REST API exposes task CRUD endpoints with normalized payloads.
                @attach REQ-API-0001/task-api-spec.md Task API Specification
                @attach REQ-API-0001/task-payload-sample.json Sample Task JSON Payload
                */
            }

            requirement <'REQ-API-0003'> dueDateValidationApi {
                doc /* API validates ISO 8601 due dates and rejects malformed inputs. */
            }

            requirement <'REQ-STR-0001'> taskPersistence {
                doc /* Active tasks are persisted reliably in storage across requests. */
            }

            requirement <'REQ-STR-0002'> completedTaskArchival {
                doc /* Completed tasks can be archived separately from active board items. */
            }

            requirement <'REQ-NTF-0001'> dueDateReminders {
                doc /* [INFERRED: src/notifier.py] Upcoming due dates trigger asynchronous reminder alerts to subscribers.
                @attach shared/reminder-policy.md Shared Reminder Delivery Policy
                */
            }
        }

        requirement <'REQ-QUAL-0001'> qualityReqs {
            doc /* Non-functional and boundary constraints enforced by model checks and tests. */

            requirement <'REQ-API-0002'> titleLengthLimit : MaxTitleLengthReq {
                doc /* Task title length limit must not exceed 120 characters. */
            }
        }
    }

    // 8. Traceability Links
    satisfy taskAppReqs.qualityReqs.titleLengthLimit by taskApp.taskApi;
    allocate taskApp.taskApi.handleTaskCrud to taskAppReqs.qualityReqs.titleLengthLimit;

    allocate taskApp.webClient.renderTaskBoard to taskAppReqs.functionalReqs.taskBoardUi;
    allocate taskApp.webClient.filterByDueDate to taskAppReqs.functionalReqs.dueDateFilterUi;
    allocate taskApp.webClient.renderReminderBanner to taskAppReqs.functionalReqs.reminderBannerUi;
    allocate taskApp.taskApi.handleTaskCrud to taskAppReqs.functionalReqs.taskCrudApi;
    allocate taskApp.taskApi.validateDueDate to taskAppReqs.functionalReqs.dueDateValidationApi;
    allocate taskApp.taskStore.persistTasks to taskAppReqs.functionalReqs.taskPersistence;
    allocate taskApp.taskStore.archiveCompletedTasks to taskAppReqs.functionalReqs.completedTaskArchival;
    allocate taskApp.taskApi.dispatchDueReminder to taskAppReqs.functionalReqs.dueDateReminders;
    allocate taskApp.notifier.sendDueDateAlert to taskAppReqs.functionalReqs.dueDateReminders;
    allocate manageTasksAndDueDates to taskAppReqs.functionalReqs.taskBoardUi;
    allocate manageTasksAndDueDates to taskAppReqs.functionalReqs.taskCrudApi;
    allocate manageTasksAndDueDates to taskAppReqs.functionalReqs.completedTaskArchival;
    allocate notifyUpcomingDeadlines to taskAppReqs.functionalReqs.dueDateReminders;
    allocate notifyUpcomingDeadlines to taskAppReqs.functionalReqs.reminderBannerUi;
}
