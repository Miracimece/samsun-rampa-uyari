-- Week 8: driver confirmation columns for TespitLoglari.
-- Run once with: sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\001_rampa_onay.sql

IF COL_LENGTH('dbo.TespitLoglari', 'OnayDurumu') IS NULL
    ALTER TABLE dbo.TespitLoglari ADD OnayDurumu tinyint NOT NULL
    CONSTRAINT DF_TespitLoglari_OnayDurumu DEFAULT (0);
GO

IF COL_LENGTH('dbo.TespitLoglari', 'OnayZamani') IS NULL
    ALTER TABLE dbo.TespitLoglari ADD OnayZamani datetime2(0) NULL;
GO

-- Historical rows were treated as ramp-activated when they were created.
UPDATE dbo.TespitLoglari
SET OnayDurumu = 1
WHERE RampaAktifEdildi = 1;
GO
