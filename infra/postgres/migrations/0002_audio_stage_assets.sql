-- Preserve an auditable audio artifact for every preprocessing step.
ALTER TABLE meeting_assets DROP CONSTRAINT IF EXISTS meeting_assets_kind_check;
ALTER TABLE meeting_assets
    ADD CONSTRAINT meeting_assets_kind_check CHECK (
        kind IN (
            'ORIGINAL_MEDIA',
            'DECODED_AUDIO',
            'ECHO_REDUCED_AUDIO',
            'NOISE_REDUCED_AUDIO',
            'VOICE_ACTIVITY_AUDIO',
            'NORMALIZED_AUDIO',
            'PEAKS',
            'VOICE_SAMPLE',
            'EXPORT'
        )
    );
