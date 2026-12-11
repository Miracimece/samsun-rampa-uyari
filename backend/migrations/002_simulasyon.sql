/* Simülasyon Merkezi şeması — idempotent, geriye dönük, yıkıcı değil.
   Çalıştırma:
   sqlcmd -S .\SQLEXPRESS -d SamsunRampaOtomasyonDB -i backend\migrations\002_simulasyon.sql

   1 = gerçek YOLO tespiti, 2 = yazılımsal simülasyon.
   Mevcut kayıtlarda Kaynak varsayılan 1 olur; UPDATE/DELETE yapılmaz.
*/
SET NOCOUNT ON;
/* Filtreli indeksler bu SET seçeneklerini zorunlu tutar (sqlcmd varsayılanı OFF olabilir). */
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET NUMERIC_ROUNDABORT OFF;
GO

IF COL_LENGTH(N'dbo.TespitLoglari', N'Kaynak') IS NULL
BEGIN
    ALTER TABLE dbo.TespitLoglari
    ADD Kaynak tinyint NOT NULL
        CONSTRAINT DF_TespitLoglari_Kaynak DEFAULT (1);
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.check_constraints
    WHERE name = N'CK_TespitLoglari_Kaynak'
      AND parent_object_id = OBJECT_ID(N'dbo.TespitLoglari')
)
BEGIN
    ALTER TABLE dbo.TespitLoglari
    ADD CONSTRAINT CK_TespitLoglari_Kaynak CHECK (Kaynak IN (1, 2));
END;
GO

IF OBJECT_ID(N'dbo.SimulasyonOturumlari', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SimulasyonOturumlari
    (
        SimulasyonID      int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimulasyonOturumlari PRIMARY KEY,
        OturumKodu        uniqueidentifier NOT NULL
                          CONSTRAINT UQ_Simulasyon_OturumKodu UNIQUE,
        SenaryoKodu       nvarchar(50) NOT NULL,
        SinifAdi          nvarchar(50) NOT NULL,
        DurakID           int NOT NULL CONSTRAINT FK_Simulasyon_Durak
                          REFERENCES dbo.Duraklar(DurakID),
        OtobusID          int NOT NULL CONSTRAINT FK_Simulasyon_Otobus
                          REFERENCES dbo.Otobusler(OtobusID),
        GuvenSkoru        decimal(5,4) NOT NULL,
        Durum             nvarchar(30) NOT NULL,
        LogID             int NULL CONSTRAINT FK_Simulasyon_Log
                          REFERENCES dbo.TespitLoglari(LogID),
        Aktif             bit NOT NULL CONSTRAINT DF_Simulasyon_Aktif DEFAULT (1),
        Aciklama          nvarchar(500) NULL,
        IdempotencyKey    nvarchar(100) NULL,
        BaslamaZamani     datetime2(0) NOT NULL
                          CONSTRAINT DF_Simulasyon_Baslama DEFAULT (SYSDATETIME()),
        SonDegisimZamani  datetime2(0) NOT NULL
                          CONSTRAINT DF_Simulasyon_SonDegisim DEFAULT (SYSDATETIME()),
        TamamlanmaZamani  datetime2(0) NULL
    );
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.check_constraints
    WHERE name = N'CK_Simulasyon_Durum'
      AND parent_object_id = OBJECT_ID(N'dbo.SimulasyonOturumlari')
)
BEGIN
    ALTER TABLE dbo.SimulasyonOturumlari
    ADD CONSTRAINT CK_Simulasyon_Durum CHECK (Durum IN (
        N'CREATED', N'DETECTING', N'DETECTED', N'WAITING_DRIVER',
        N'APPROVED', N'REJECTED', N'RAMP_OPENING', N'RAMP_OPEN',
        N'RAMP_CLOSING', N'COMPLETED', N'TIMEOUT', N'CANCELLED', N'HATA'
    ));
END;
GO

/* Aynı araç için ikinci aktif oturum hem uygulamada hem DB'de engellenir. */
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'UX_Simulasyon_Aktif_Otobus'
      AND object_id = OBJECT_ID(N'dbo.SimulasyonOturumlari')
)
BEGIN
    CREATE UNIQUE INDEX UX_Simulasyon_Aktif_Otobus
    ON dbo.SimulasyonOturumlari(OtobusID)
    WHERE Aktif = 1;
END;
GO

/* Aynı IdempotencyKey yeniden başlatmadan sonra da tek oturum üretir. */
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'UX_Simulasyon_Idempotency'
      AND object_id = OBJECT_ID(N'dbo.SimulasyonOturumlari')
)
BEGIN
    CREATE UNIQUE INDEX UX_Simulasyon_Idempotency
    ON dbo.SimulasyonOturumlari(IdempotencyKey)
    WHERE IdempotencyKey IS NOT NULL;
END;
GO

IF OBJECT_ID(N'dbo.SimulasyonOlaylari', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SimulasyonOlaylari
    (
        OlayID        bigint IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimulasyonOlaylari PRIMARY KEY,
        SimulasyonID  int NOT NULL CONSTRAINT FK_SimOlay_Oturum
                      REFERENCES dbo.SimulasyonOturumlari(SimulasyonID),
        OlayTuru      nvarchar(50) NOT NULL,
        OncekiDurum   nvarchar(30) NULL,
        YeniDurum     nvarchar(30) NULL,
        Detay         nvarchar(1000) NULL,
        OlayZamani    datetime2(0) NOT NULL
                      CONSTRAINT DF_SimOlay_Zamani DEFAULT (SYSDATETIME())
    );
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = N'IX_SimOlay_Oturum'
      AND object_id = OBJECT_ID(N'dbo.SimulasyonOlaylari')
)
BEGIN
    CREATE INDEX IX_SimOlay_Oturum
    ON dbo.SimulasyonOlaylari(SimulasyonID, OlayID);
END;
GO

PRINT N'002_simulasyon: şema hazır (idempotent).';
GO
