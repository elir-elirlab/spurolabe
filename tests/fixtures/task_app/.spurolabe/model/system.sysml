package TaskApp {
    private import ScalarValues::*;

    // Payload and signal definitions (use item def to avoid name-conflict warnings).
    item def TaskPayload;
    item def StoreQuery;
    item def CompleteTask;

    // Port definitions for component boundaries.
    port def ApiPort {
        in item req : TaskPayload;
        out item res : TaskPayload;
    }

    port def StorePort {
        in item query : StoreQuery;
        out item result : TaskPayload;
    }

    // State machine for task lifecycle behavior.
    state def TaskLifecycle {
        entry; then open;
        state open;
        state completed;
        // Include an explicit accept trigger to prevent triggerless closed loops.
        transition open_to_completed
            first open
            accept CompleteTask
            then completed;
    }

    // Component definitions (coarse-grained structural boundaries, no IDs on definitions).
    part def WebClientDef {
        doc /* TypeScript React UI for listing, creating, and filtering tasks. */
        port apiOut : ~ApiPort;
        perform action <'FUNC-UI-0001'> renderTaskList {
            doc /* Render the main task list and creation form. */
        }
        perform action <'FUNC-UI-0002'> filterByDueDate {
            doc /* Filter visible tasks by due date criteria. */
        }
    }

    part def TaskApiDef {
        doc /* Python FastAPI backend providing REST endpoints and validation. */
        attribute maxTitleLength : Integer = 100;
        port apiIn : ApiPort;
        port storeOut : ~StorePort;
        perform action <'FUNC-API-0001'> handleTaskCrud {
            doc /* Handle task creation, retrieval, update, and deletion requests. */
        }
        perform action <'FUNC-API-0002'> validateDueDate {
            doc /* Validate task due date formatting and constraints. */
        }
    }

    part def TaskStoreDef {
        doc /* Python storage layer persisting tasks and supporting queries. */
        port storeIn : StorePort;
        perform action <'FUNC-STR-0001'> persistTasks {
            doc /* Save and load task records reliably. */
        }
    }

    part def TaskSystemDef {
        doc /* Root system architecture connecting WebClient, TaskApi, and TaskStore. */
        part webClient : WebClientDef;
        part taskApi : TaskApiDef;
        part taskStore : TaskStoreDef;

        connect webClient.apiOut to taskApi.apiIn;
        connect taskApi.storeOut to taskStore.storeIn;

        exhibit state lifecycle : TaskLifecycle;
    }

    // Root system usage.
    part <'FUNC-SYS-0001'> taskApp : TaskSystemDef {
        doc /* Root task management web application instance. */
    }

    // Flat requirement definitions (no IDs on definitions).
    requirement def MaxTitleLengthReq {
        subject api : TaskApiDef;
        require constraint { api.maxTitleLength <= 120 }
    }

    // Requirement tree (parent + leaf requirements).
    requirement <'REQ-SYS-0001'> taskSystemReqs {
        doc /* Top-level requirements for the Task Management Web Application. */

        requirement <'REQ-UI-0001'> taskListUi {
            doc /* Users can view existing tasks and submit new tasks in the UI. */
        }

        requirement <'REQ-UI-0002'> dueDateFilterUi {
            doc /* Users can filter tasks by their due date in the UI. */
        }

        requirement <'REQ-API-0001'> taskCrudApi {
            doc /* REST API exposes task CRUD endpoints. */
        }

        requirement <'REQ-API-0002'> titleLengthLimit : MaxTitleLengthReq {
            doc /* Task title length limit must not exceed 120 characters. */
        }

        requirement <'REQ-STR-0001'> taskPersistence {
            doc /* Tasks are persisted reliably in storage across requests. */
        }
    }

    // Traceability links: satisfy and allocate from usages to requirements.
    satisfy taskSystemReqs.titleLengthLimit by taskApp.taskApi;
    allocate taskApp.webClient.renderTaskList to taskSystemReqs.taskListUi;
    allocate taskApp.webClient.filterByDueDate to taskSystemReqs.dueDateFilterUi;
    allocate taskApp.taskApi.handleTaskCrud to taskSystemReqs.taskCrudApi;
    allocate taskApp.taskApi.validateDueDate to taskSystemReqs.taskCrudApi;
    allocate taskApp.taskStore.persistTasks to taskSystemReqs.taskPersistence;
}
