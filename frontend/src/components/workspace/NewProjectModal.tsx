import { useEffect, useId, useState, type FormEvent, type ReactElement } from 'react';
import { useAppState } from '../../hooks';
import {
  analyzeProject,
  discoverMcpServers,
  getErrorMessage,
  PROJECT_TYPE_OPTIONS,
} from '../../services';
import type { ProjectType } from '../../types';
import { Button, Input, Modal, Select, Textarea } from '../ui';

export interface NewProjectModalProps {
  open: boolean;
  onClose: () => void;
}

export function NewProjectModal({ open, onClose }: NewProjectModalProps): ReactElement {
  const { createProject } = useAppState();
  const formId = useId();
  const [name, setName] = useState('');
  const [projectType, setProjectType] = useState<ProjectType>('general');
  const [description, setDescription] = useState('');
  const [initialPrompt, setInitialPrompt] = useState('');
  const [nameError, setNameError] = useState<string | undefined>(undefined);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      setName('');
      setProjectType('general');
      setDescription('');
      setInitialPrompt('');
      setNameError(undefined);
      setSubmitError(null);
      setIsSubmitting(false);
    }
  }, [open]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setNameError('Project name is required.');
      return;
    }

    setNameError(undefined);
    setSubmitError(null);
    setIsSubmitting(true);

    const trimmedPrompt = initialPrompt.trim();
    const trimmedDesc = description.trim();
    const analysisPrompt =
      trimmedPrompt ||
      trimmedDesc ||
      `Build a ${projectType.replace('_', ' ')} project named ${trimmedName}`;

    try {
      const created = await createProject({
        name: trimmedName,
        projectType,
        description: trimmedDesc,
        naturalLanguagePrompt: trimmedPrompt || analysisPrompt,
        developmentGoal: trimmedPrompt || analysisPrompt,
        openWorkspace: true,
      });

      try {
        await analyzeProject(created.id, { prompt: analysisPrompt });
        await discoverMcpServers(created.id);
      } catch {
        // Keep the created project open even if AI analysis/discovery fails
      }

      onClose();
    } catch (err) {
      setSubmitError(getErrorMessage(err, 'Failed to create project.'));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={() => {
        if (!isSubmitting) onClose();
      }}
      title="Create New Project"
      subtitle="Persists a new project workspace in PostgreSQL via the FastAPI backend."
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button
            type="submit"
            form={formId}
            variant="primary"
            disabled={isSubmitting}
          >
            {isSubmitting ? 'Creating & Analyzing…' : 'Create & Analyze MCP'}
          </Button>
        </>
      }
    >
      <form id={formId} className="workspace-form-stack" onSubmit={(e) => void handleSubmit(e)} noValidate>
        {submitError ? (
          <div className="callout ai-callout-danger" role="alert">
            <span>{submitError}</span>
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
          disabled={isSubmitting}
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
          disabled={isSubmitting}
          onChange={(event) => setProjectType(event.target.value as ProjectType)}
        />

        <Textarea
          label="Description"
          placeholder="Short summary of what this workspace is organizing..."
          rows={3}
          value={description}
          disabled={isSubmitting}
          onChange={(event) => setDescription(event.target.value)}
        />

        <Textarea
          label="Initial Prompt (Optional)"
          placeholder="Describe the automation or MCP workflow goal you plan to refine later..."
          rows={3}
          hint="Stored in PostgreSQL as your initial request and starting development goal."
          value={initialPrompt}
          disabled={isSubmitting}
          onChange={(event) => setInitialPrompt(event.target.value)}
        />
      </form>
    </Modal>
  );
}
