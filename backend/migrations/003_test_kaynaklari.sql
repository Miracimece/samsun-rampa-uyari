-- 002 sonrasında. 1 kamera, 2 simülasyon, 3 manuel, 4 video.
SET XACT_ABORT ON;
BEGIN TRANSACTION;
IF OBJECT_ID(N'dbo.CK_TespitLoglari_Kaynak', N'C') IS NOT NULL
    ALTER TABLE dbo.TespitLoglari DROP CONSTRAINT CK_TespitLoglari_Kaynak;
ALTER TABLE dbo.TespitLoglari WITH CHECK
    ADD CONSTRAINT CK_TespitLoglari_Kaynak CHECK (Kaynak IN (1,2,3,4));
COMMIT TRANSACTION;
