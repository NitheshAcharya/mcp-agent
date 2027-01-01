import { useEffect, useId, useRef, useState, type FormEvent, type ReactElement } from 'react';
import { useAppState } from '../../hooks';
import {
  analyzeProject,
  discoverMcpServers,
  getErrorMessage,
  PROJECT_TYPE_OPTIONS,
} from '../../services';
import type { Project, ProjectType } from '../../types';
import { Button, Input, Modal, Select, Textarea } from '../ui';

export interface NewProjectModalProps {
  open: boolean;
  onClose: () => void;
}

type CreationPhase = 'idle' | 'creating' | 'analyzing' | 'discovering' | 'completed';

interface FlowErrors {
  analysis: string | null;
  discovery: string | null;
}

const PHASE_LABEL: Record<Exclude<CreationPhase, 'idle' | 'completed'>, string> = {
  creating: 'Creating project in PostgreSQL…',
  analyzing: 'Running AI requirement analysis…',
  discovering: 'Discovering compatible MCP servers…',
};

function isProcessingPhase(phase: CreationPhase): boolean {
  return phase === 'creating' || phase === 'analyzing' || phase === 'discovering';
}

export function NewProjectModal({ open, onClose }: NewProjectModalProps): ReactElement {
  const { createProject, navigate, refreshAll } = useAppState();
  const formId = useId();
  const inFlightRef = useRef(false);
  const [name, setName] = useState('');
  const [projectType, setProjectType] = useState<ProjectType>('general');
  const [description, setDescription] = useState('');
  const [initialPrompt, setInitialPrompt] = useState('');
  const [nameError, setNameError] = useState<string | undefined>(undefined);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [phase, setPhase] = useState<CreationPhase>('idle');
  const [createdProject, setCreatedProject] = useState<Project | null>(null);
  const [flowErrors, setFlowErrors] = useState<FlowErrors>({
    analysis: null,
    discovery: null,
  });

  const isProcessing = isProcessingPhase(phase);
  const isLocked = isProcessing || Boolean(createdProject);

  useEffect(() => {
    if (open) {
      setName('');
      setProjectType('general');
      setDescription('');
      setInitialPrompt('');
      setNameError(undefined);
      setSubmitError(null);
      setPhase('idle');
      setCreatedProject(null);
      setFlowErrors({ analysis: null, discovery: null });
      inFlightRef.current = false;
    }
  }, [open]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    // Prevent duplicate project creation while a flow is in flight or already created.
    if (inFlightRef.current || isProcessing || createdProject) {
      return;
    }

    const trimmedName = name.trim();
    if (!trimmedName) {
      setNameError('Project name is required.');
      return;
    }

    setNameError(undefined);
    setSubmitError(null);
    setFlowErrors({ analysis: null, discovery: null });

    const trimmedPrompt = initialPrompt.trim();
    const trimmedDescription = description.trim();
    const typeLabel =
      PROJECT_TYPE_OPTIONS.find((option) => option.value === projectType)?.label ??
      projectType.replace(/_/g, ' ');
    const analysisPrompt =
      trimmedPrompt ||
      trimmedDescription ||
      `Build a project named ${trimmedName} (${typeLabel}).`;
    const storedPrompt = trimmedPrompt || analysisPrompt;

    inFlightRef.current = true;
    setPhase('creating');
    try {
      const created = await createProject({
        name: trimmedName,
        projectType,
        description: trimmedDescription,
        naturalLanguagePrompt: storedPrompt,
        developmentGoal: storedPrompt,
        openWorkspace: false,
      });
      setCreatedProject(created);

      let analysisError: string | null = null;
      let discoveryError: string | null = null;

      setPhase('analyzing');
      try {
        await analyzeProject(created.id, { prompt: analysisPrompt });
      } catch (err) {
        analysisError = getErrorMessage(
          err,
          'Requirement analysis failed. You can retry it from the project workspace.',
        );
        discoveryError =
          'MCP discovery was skipped because requirement analysis did not complete.';
      }

      if (!analysisError) {
        setPhase('discovering');
        try {
          await discoverMcpServers(created.id);
        } catch (err) {
          discoveryError = getErrorMessage(
            err,
            'MCP discovery failed. You can retry it from the project workspace.',
          );
        }
      }

      setFlowErrors({ analysis: analysisError, discovery: discoveryError });
      setPhase('completed');
      void refreshAll();

      if (!analysisError && !discoveryError) {
        onClose();
        navigate('workspace');
      }
    } catch (err) {
      setSubmitError(getErrorMessage(err, 'Failed to create project.'));
      setPhase('idle');
    } finally {
      inFlightRef.current = false;
    }
  };

  const handleOpenWorkspace = () => {
    onClose();
    navigate('workspace');
  };

  const hasFlowErrors = Boolean(flowErrors.analysis || flowErrors.discovery);

  return (
    <Modal
      open={open}
      onClose={() => {
        if (!isProcessing) onClose();
      }}
      title="Create New Project"
      subtitle="Persists a new project workspace in PostgreSQL via the FastAPI backend."
      footer={
        <>
          <Button
            variant="ghost"
            onClick={onClose}
            disabled={isProcessing}
          >
            {createdProject ? 'Close' : 'Cancel'}
          </Button>
          {createdProject ? (
            <Button variant="primary" onClick={handleOpenWorkspace}>
              Open Workspace
            </Button>
          ) : (
            <Button
              type="submit"
              form={formId}
              variant="primary"
              disabled={isProcessing}
            >
              {isProcessing ? 'Creating & Analyzing…' : 'Create & Analyze MCP'}
            </Button>
          )}
        </>
      }
    >
      <form id={formId} className="workspace-form-stack" onSubmit={(e) => void handleSubmit(e)} noValidate>
        {submitError ? (
          <div className="callout ai-callout-danger" role="alert">
            <span>{submitError}</span>
          </div>
        ) : null}

        {isProcessing ? (
          <div className="callout ai-callout-warning" role="status" aria-live="polite">
            <div className="ai-callout-content">
              <strong>Setting up your project…</strong>
              <span>{PHASE_LABEL[phase as Exclude<CreationPhase, 'idle' | 'completed'>]}</span>
              <span className="text-caption">
                Keep this window open while the project is saved, analyzed, and matched with MCP servers.
              </span>
            </div>
          </div>
        ) : null}

        {createdProject && !isProcessing ? (
          <div
            className={`callout ${hasFlowErrors ? 'ai-callout-warning' : 'ai-callout-success'}`}
            role={hasFlowErrors ? 'alert' : 'status'}
          >
            <div className="ai-callout-content">
              <strong>Project &ldquo;{createdProject.name}&rdquo; was created and saved.</strong>
              {flowErrors.analysis ? (
                <span>Requirement analysis: {flowErrors.analysis}</span>
              ) : null}
              {flowErrors.discovery ? (
                <span>MCP discovery: {flowErrors.discovery}</span>
              ) : null}
              {hasFlowErrors ? (
                <span className="text-caption">
                  Your project is preserved. Open the workspace to review details or retry the failed step.
                </span>
              ) : (
                <span>Requirement analysis and MCP discovery completed successfully.</span>
              )}
            </div>
          </div>
        ) : null}

        <Input
          label="Project Name"
          placeholder="e.g., Release Notes & PR Auditor"
          value={name}
          onChange={(event) => {
            setName(event.target.value);
            if (nameError && event.target.value.trim()) {
              setNameError(undefined);
            }
          }}
          error={nameError}
          disabled={isLocked}
          required
          autoFocus
        />

        <Select
          label="Project Type"
          options={PROJECT_TYPE_OPTIONS.map((opt) => ({
            value: opt.value,
            label: opt.label,
          }))}
          value={projectType}
          disabled={isLocked}
          onChange={(event) => setProjectType(event.target.value as ProjectType)}
        />

        <Textarea
          label="Description"
          placeholder="Short summary of what this workspace is organizing..."
          rows={3}
          value={description}
          disabled={isLocked}
          onChange={(event) => setDescription(event.target.value)}
        />

        <Textarea
          label="Initial Prompt (Optional)"
          placeholder="Describe the automation or MCP workflow goal you plan to refine later..."
          rows={3}
          hint="Stored in PostgreSQL as your initial request and starting development goal."
          value={initialPrompt}
          disabled={isLocked}
          onChange={(event) => setInitialPrompt(event.target.value)}
        />
      </form>
    </Modal>
  );
}
