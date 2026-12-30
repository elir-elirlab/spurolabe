package StarterSystem {
    // External actor definitions (not instantiated in system assembly).
    part def User {
        doc /* Primary user interacting with the application. */
    }

    // Coarse-grained component definition (no REQ/FUNC/UC IDs on definitions).
    part def AppCoreDef {
        doc /* Core application component responsible for primary user workflows. */

        perform action <'FUNC-APP-0001'> runCoreWorkflow {
            doc /* Execute the primary application workflow. */
        }
    }

    // Root system usage.
    part <'FUNC-SYS-0001'> starterApp : AppCoreDef {
        doc /* Root starter application system. */
    }

    // Use case layer (black-box user goals; subject must appear before actor).
    use case <'UC-APP-0001'> executeCoreWorkflow {
        doc /* Run the application's primary user workflow end-to-end. */
        subject sys = starterApp;
        actor user : User;
        objective {
            doc /* Complete the user's primary goal reliably. */
        }
    }

    // Requirement hierarchy: parent requirement nesting verifiable leaf requirements.
    requirement <'REQ-SYS-0001'> systemRequirements {
        doc /* Top-level system requirements. */

        requirement <'REQ-APP-0001'> coreWorkflowAvailable {
            doc /* The primary application workflow completes successfully. */
        }
    }

    // Allocate functional and use case usages to requirements.
    allocate starterApp.runCoreWorkflow to systemRequirements.coreWorkflowAvailable;
    allocate executeCoreWorkflow to systemRequirements.coreWorkflowAvailable;
}
